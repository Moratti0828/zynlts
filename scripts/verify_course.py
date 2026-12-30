#!/usr/bin/env python3
"""Run offline course checks in isolated state and retain actual logs/costs."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def revision():
    """A source archive also works offline without Git metadata."""
    if not (ROOT / '.git').exists() or not shutil.which('git'):
        return None
    result = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True)
    return result.stdout.strip() if not result.returncode else None


def test_count(log):
    """A skipped or empty unittest suite must not be reported as full coverage."""
    result = re.search(r"^Ran ([1-9][0-9]*) tests? in [^\n]+\n\s*OK\s*\Z", log, re.M)
    return int(result.group(1)) if result else None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--history', action='store_true', help='Verify source provenance and hosted timing against a full Git checkout')
    args = parser.parse_args(argv)
    if sys.version_info < (3, 11):
        parser.error('Python 3.11+ required')
    for module in ['tokenizers', 'jinja2']:
        __import__(module)  # Fail explicitly instead of silently skipping exact-budget coverage.
    if not shutil.which('node'):
        parser.error('Node.js is required for frontend checks')
    args.output.mkdir(parents=True, exist_ok=False)
    checks = [
        ('python-tests', [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v']),
        ('demo-frontend', ['node', 'tests/test_live_demo_frontend.js']),
        ('reference-frontend', ['node', 'tests/test_public_reference_frontend.js']),
        ('methodology-frontend', ['node', 'tests/test_methodology_frontend.js']),
        ('overview-frontend', ['node', 'tests/test_overview_frontend.js']),
        ('abilities-frontend', ['node', 'tests/test_abilities_frontend.js']),
        ('large-study-frontend', ['node', 'tests/test_large_study_frontend.js']),
        ('live-charts-frontend', ['node', 'tests/test_live_charts.js']),
        ('history-integrity', [sys.executable, 'scripts/verify_expansion_delivery_20261025.py']),
        ('peer-regression', [sys.executable, 'scripts/verify_peer.py']),
        ('shortcut-audit', [sys.executable, 'scripts/audit_shortcuts.py']),
        ('exp001-replay', [sys.executable, 'scripts/verify_exp001.py']),
        ('paired-pilot', [sys.executable, '-B', '-S', 'scripts/paired_pilot.py', 'verify', 'evidence/dev-pair-01']),
        ('sample-trace', [sys.executable, '-B', '-S', 'scripts/trace_examples.py']),
        ('citation-trial', [sys.executable, '-B', '-S', 'scripts/citation_trial.py', 'verify', 'evidence/dev-id-02']),
        ('source-readiness', [sys.executable, '-B', '-S', 'scripts/audit_source_readiness.py',
                              '--check', 'evidence/strict-20261227/source-readiness.json']),
        ('source-dates', [sys.executable, '-B', '-S', 'scripts/source_dates.py',
                          '--check', 'evidence/source-dates/summary.json']),
        ('candidate-previews', [sys.executable, '-B', '-S', 'scripts/verify_candidate_previews.py']),
        ('sv-current', [sys.executable, '-B', '-S', 'scripts/verify_sv_current.py']),
        ('sv-replay', [sys.executable, '-B', '-S', 'scripts/verify_sv_review.py']),
        ('defense-drill', [sys.executable, 'scripts/course_defense_drill.py', '--output', str(args.output.resolve() / 'defense-drill')]),
    ]
    if args.history:
        checks.extend([
            ('recheck-history', [sys.executable, '-B', '-S', 'scripts/verify_recheck.py', '--history']),
            ('peer-sensitivity', [sys.executable, '-B', '-S', 'scripts/peer_sensitivity.py']),
            ('peer-history', [sys.executable, '-B', '-S', 'scripts/verify_peer_history.py']),
            ('iteration-history', [sys.executable, '-B', '-S', 'scripts/verify_iteration.py', '--current',
                                   '--check', 'evidence/milestones/iteration.json']),
            ('corpus-delivery', [sys.executable, '-B', '-S', 'scripts/check_corpus_delivery.py']),
            ('milestone-bytes', [sys.executable, '-B', '-S', 'scripts/rebuild_milestones.py']),
            ('milestone-history', [sys.executable, '-B', '-S', 'scripts/trace_milestones.py']),
            ('source-history', [sys.executable, '-B', '-S', 'scripts/verify_provenance.py', '--require-history']),
            ('exp001-original', [sys.executable, '-B', '-S', 'scripts/verify_exp001.py', '--history',
                                 '--replicate', 'evidence/strict-20261227/original-linux.json',
                                 '--source-commit', 'd80c5f9b0571f6c61a81cbb989d2d53acfe9e47a',
                                 '--result-sha256', 'c4dc92ff7468adb8921f2c839f3306facc46dfb592b526c3e940613837e88fe4']),
            ('exp001-hosted', [sys.executable, '-B', '-S', 'scripts/verify_exp001.py', '--history',
                               '--replicate', 'evidence/strict-20261227/ubuntu-exp001.json',
                               '--source-commit', '81d36b441e18eb4e1692519b812b5823b8f12ec7',
                               '--result-sha256', 'b9c51c16e83b79b52d4c6782f56cacafedd0e32e0585cf6c458c6386ac860e2c']),
        ])
    rows = []
    with tempfile.TemporaryDirectory(prefix='reading-course-') as state:
        env = dict(os.environ, PYTHON=sys.executable, READING_BENCH_DATA_DIR=state, PYTHONIOENCODING='utf-8')
        for name, command in checks:
            start = time.perf_counter()
            try:
                result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, encoding='utf-8', timeout=180)
                output, code = result.stdout + result.stderr, result.returncode
            except subprocess.TimeoutExpired as exc:
                output, code = str(exc), 124
            elapsed = time.perf_counter() - start
            log = args.output / (name + '.log')
            log.write_text(output, encoding='utf-8')
            logged = ['python' if c == sys.executable else c for c in command]
            if name == 'defense-drill':
                logged[-1] = '<output>/defense-drill'
            rows.append({'name': name, 'command': logged,
                         'exit_code': code, 'elapsed_s': elapsed, 'log': log.name,
                         'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest()})
    count = test_count((args.output / 'python-tests.log').read_text(encoding='utf-8'))
    paths = sorted({p for directory in ['backend', 'scripts', 'tests', 'frontend', 'data/diagnostics', 'data/annotation',
                                         'review/round-2', 'review/receipts', 'review/sv-q14', 'evidence/dev-pair-01',
                                         'evidence/milestones', 'evidence/source-dates', 'evidence/dev-id-02']
                    for p in (ROOT / directory).rglob('*')
                    if p.is_file() and '__pycache__' not in p.parts and not p.name.startswith('.')}
                   | set((ROOT / 'data/candidates').glob('*/source-discovery.json'))
                   | {ROOT / name for name in ['docs/experiments/DEV-PAIR-01.md', 'docs/experiments/DEV-ID-02.md',
                                                'evidence/strict-20261227/source-readiness.json',
                                                'evidence/strict-20261227/ubuntu-exp001.json',
                                                'evidence/strict-20261227/original-linux.json',
                                                'data/benchmark-spec-v2.json', 'requirements-tokenizer.txt',
                                                '.github/workflows/verify.yml', 'data/corpus.json']})
    report = {'executed_at': dt.datetime.now(dt.timezone.utc).isoformat(),
              'git_head': revision(),
              'node': subprocess.check_output(['node', '--version'], text=True).strip(),
              'python': platform.python_version(), 'platform': platform.platform(),
              'status': 'PASS' if count and all(r['exit_code'] == 0 for r in rows) else 'FAIL',
              'python_tests_without_skips': count,
              'checks': rows, 'model_calls': 0, 'scope': 'offline tests and archived evidence integrity; no new model inference',
              'source_sha256': {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}}
    (args.output / 'verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': report['status'], 'checks': rows}, ensure_ascii=False))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
