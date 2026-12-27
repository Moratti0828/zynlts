"""Offline spatial-context boundary test. All labels, predictions, gates and timings are synthetic."""
import argparse
import hashlib
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys
import tempfile
import numpy as np


def emit(**data):
    print(json.dumps(data, sort_keys=True, allow_nan=False))


def digest(values):
    return hashlib.sha256(np.asarray(values, dtype="<i8").tobytes()).hexdigest()


def test(profile, neutral, recovered, gap):
    n = 1519
    ids = np.arange(n)
    labels = ids % 5
    margins = ids / 2048
    mask = exact_low_margin_mask(margins, .4, ids)
    assert mask.sum() == 608 and not mask[-1]
    base = labels.copy()
    base[:336] = (labels[:336] + 1) % 5
    if not neutral:
        base[-1] = (labels[-1] + 1) % 5

    def fix(count):
        p = base.copy()
        p[:count] = labels[:count]
        assert np.array_equal(p[~mask], base[~mask])
        return p

    top, space, dense = fix(44), fix(44 + recovered), fix(44 + gap)
    preds = dict(attention_topk=top, attention_spatial_context=space, attention_random_context=top)
    additive = profile == "spatial_context_additive_audit"
    opts = argparse.Namespace(bootstrap_repetitions=200, seed=42, low_size=224, high_size=512,
        low_crop_size=256, high_crop_size=528, cls_weight=.5, profile=profile, methods=list(preds),
        route_rate=.4, k=196, detail_k=196 if additive else 147, context_grid_size=7,
        dense_layers=2, margin_space="probability", dataset_path=None,
        expected_224_top1=float((labels==base).mean()*100), expected_all_full512_top1=None,
        expected_dense_fallback_top1=None, reproduction_tolerance=.01, require_dense_reproduction=False)
    _validate_static_protocol(opts)
    count = int(mask.sum())
    timing = {k:dict(seconds=v*count/1000, samples=count, milliseconds_per_sample=v)
              for k,v in [("attention_topk", .4), ("attention_spatial_context",.4),
                          ("attention_random_context",.4), ("full512_routed",1.)]}
    gate = dict(checked=True, passed=True, max_abs_logit_error=0., same_predictions=True)
    low = dict(labels=labels, predictions=base, margins=margins, extraction_gate=gate)
    high = dict(predictions=preds, full_predictions=dense, all_full_predictions=dense, timing=timing,
                attention_alignment={}, k_all_gate=gate, routed_full_replay_gate=gate,
                mass_gate=dict(checked=True, passed=True, max_abs_mass_error=0.))
    checkpoint = dict(args=dict(dataset="synthetic", increment=5), cur_task=0, total_classes=5)
    summary = _summarize(Path("synthetic"), checkpoint, low, high, mask, "fixed", "fixed",
                         Sparse512Geometry(), opts)
    diag = summary["spatial_context_diagnostic"]
    key = "recovers_at_least_60pct_top196_to_dense_gap"
    a, b, c = (int((p==labels).sum()) for p in (top, space, dense))
    assert (b-a,c-a) == (recovered,gap)
    exact = c>a and 5*(b-a)>=3*(c-a)
    reported = diag["solution_checks"][key]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root/"summary.json").write_text(json.dumps(summary,allow_nan=False),encoding="utf-8")
        np.savez_compressed(root/"per_sample.npz",sample_id=ids,target=labels,
                pred_global224=base,pred_full512_all=dense,pred_full512_fallback=dense,
                margin=margins,routed=mask,**{"pred_"+k:v for k,v in preds.items()})
        out,err = io.StringIO(),io.StringIO()
        with redirect_stdout(out),redirect_stderr(err):
            try:
                status = main(["verify",str(root)])
            except SystemExit as exc:
                status = exc.code
    others = {k:v for k,v in summary["decision_checks"].items() if k!=key}
    emit(case="Q14",synthetic=True,profile=profile,static_protocol="PASS",samples=n,
         sample_1518_correct_for_all=neutral,routed_count=count,routed_id_sha256=digest(ids[mask]),
         routed_prediction_sha256=digest(np.stack([p[mask] for p in (base,top,space,dense)])),
         correct_224=int((base==labels).sum()),correct_top196=a,correct_spatial=b,correct_dense=c,
         recovered=b-a,gap=c-a,display_fraction=diag["top196_to_full512_gap_closed_fraction"],
         exact=exact,reported=reported,solution_sufficient=diag["solution_sufficient"],
         part_of_final_gate=key in summary["decision_checks"],decision=summary["decision"],
         other_failed=[k for k,v in others.items() if not v],
         verify_exit=status,verify_error=err.getvalue().strip())
    return (reported == exact and status==0 and (additive or summary["decision_checks"][key]==exact))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo",type=Path)
    parser.add_argument("--require-consistency",action="store_true")
    args = parser.parse_args()
    root = args.repo.resolve()
    sys.path.insert(0,str(root))
    from scripts.eval_attention_sparse512 import _validate_static_protocol, _summarize
    from utils.attention_sparse512 import Sparse512Geometry, exact_low_margin_mask
    from sparsevision.cli import main
    files = ("scripts/eval_attention_sparse512.py","sparsevision/verify.py","sparsevision/budget.py")
    emit(case="source",sha256={k:hashlib.sha256((root/k).read_bytes()).hexdigest() for k in files})
    results = [test(profile,neutral,s,d)
               for profile in ("spatial_context_audit","spatial_context_additive_audit")
               for s,d in [(15,25),(14,25),(16,25),(15,0),(15,-1)]
               for neutral in (False,True)]
    emit(case="summary",total=len(results),inconsistent=results.count(False))
    if args.require_consistency and not all(results):
        sys.exit(1)
