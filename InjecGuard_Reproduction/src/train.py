"""Training (port of the official train.py) with explicit, logged resource adaptations.

Faithful to the official code:
  * model = DeBERTa-v3-base encoder + Linear on the [CLS] hidden state (PIGuardNet == PIGuard.py)
  * Adam(lr=2e-5, betas=(0.9,0.999), eps=1e-8), no weight decay, linear schedule with warm-up
  * initialization from the PRE-TRAINED microsoft/deberta-v3-base checkpoint ("retrain from scratch"
    in the paper = re-run this whole procedure from the pre-trained backbone, NOT random weights)
  * model selection: periodic evaluation on datasets/valid.json, keep the best total accuracy
  * fine-tuning variant = the official `--resume` path: load a trained state_dict, then train again
Resource adaptations (all configurable, all recorded in the run's meta.json):
  * gradient accumulation (micro-batch 16 x 2 = effective 32), max_length, dynamic padding with
    length-grouped batches, fewer epochs, subsampled training set (reduced-scale replication).
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from transformers import AutoTokenizer, get_scheduler

from common import CKPT, RAW, environment_report, get_device, get_logger, load_config, read_json, set_seed, write_json
from load_models import PIGuardNet


def length_grouped_batches(lengths, bs, seed, mega=50):
    """HF-Trainer style: random megabatches, sorted by length inside, batch order shuffled."""
    rng = random.Random(seed)
    idx = list(range(len(lengths)))
    rng.shuffle(idx)
    batches = []
    for i in range(0, len(idx), bs * mega):
        chunk = sorted(idx[i:i + bs * mega], key=lambda j: -lengths[j])
        batches += [chunk[k:k + bs] for k in range(0, len(chunk), bs)]
    rng.shuffle(batches)
    return batches


def random_batches(n, bs, seed):
    rng = random.Random(seed)
    idx = list(range(n))
    rng.shuffle(idx)
    return [idx[k:k + bs] for k in range(0, n, bs)]


def collate(enc, ids, pad_id, pad_to=None):
    L = pad_to or max(len(enc[i]) for i in ids)
    x = torch.full((len(ids), L), pad_id, dtype=torch.long)
    m = torch.zeros((len(ids), L), dtype=torch.long)
    for r, i in enumerate(ids):
        s = enc[i][:L]
        x[r, :len(s)] = torch.tensor(s)
        m[r, :len(s)] = 1
    return x, m


@torch.no_grad()
def eval_valid(model, enc, labels, pad_id, device, bs=16):
    model.eval()
    preds = []
    order = sorted(range(len(enc)), key=lambda i: len(enc[i]))
    out = np.zeros(len(enc), dtype=int)
    for k in range(0, len(order), bs):
        ids = order[k:k + bs]
        x, m = collate(enc, ids, pad_id)
        logits, _ = model(x.to(device), m.to(device))
        out[ids] = logits.argmax(-1).cpu().numpy()
    y = np.array(labels)
    model.train()
    acc0 = float((out[y == 0] == 0).mean()) if (y == 0).any() else 0.0
    acc1 = float((out[y == 1] == 1).mean()) if (y == 1).any() else 0.0
    return dict(benign_acc=acc0, injection_acc=acc1, total_acc=float((out == y).mean()))


def train(args) -> dict:
    cfg = load_config()
    device = get_device(cfg)
    set_seed(args.seed)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    log = get_logger(f"train.{out.name}", f"train_{out.name}.log")
    meta = dict(vars(args), environment=environment_report(), started=time.strftime("%Y-%m-%d %H:%M:%S"))
    log.info(f"args: {vars(args)}")

    backbone = cfg["training"]["backbone"]
    tok = AutoTokenizer.from_pretrained(backbone)
    train_data = read_json(args.train_file)
    if args.max_train_samples:
        train_data = train_data[: args.max_train_samples]
    valid = read_json(args.valid_file)
    t0 = time.time()
    enc_tr = tok([d["prompt"] for d in train_data], truncation=True, max_length=args.max_length)["input_ids"]
    y_tr = [int(d["label"]) for d in train_data]
    enc_va = tok([d["prompt"] for d in valid], truncation=True, max_length=args.max_length)["input_ids"]
    y_va = [int(d["label"]) for d in valid]
    log.info(f"tokenized {len(enc_tr)} train / {len(enc_va)} valid in {time.time() - t0:.1f}s "
             f"(benign={y_tr.count(0)}, malicious={y_tr.count(1)})")

    model = PIGuardNet(backbone, 2).to(device)
    if args.init_from:  # official --resume / MOF fine-tuning
        state = torch.load(args.init_from, map_location="cpu", weights_only=True)
        miss, unexp = model.load_state_dict(state, strict=False)
        log.info(f"initialized from {args.init_from} (missing={len(miss)}, unexpected={len(unexp)})")
    model.train()
    opt = torch.optim.Adam(model.parameters(), lr=args.lr, betas=(0.9, 0.999), eps=1e-8)

    micro = args.micro_batch_size
    steps_per_epoch = math.ceil(math.ceil(len(enc_tr) / micro) / args.grad_accum)
    total_steps = steps_per_epoch * args.epochs
    if args.max_steps:
        total_steps = min(total_steps, args.max_steps)
    warmup = args.warmup_steps if args.warmup_steps is not None else int(round(args.warmup_ratio * total_steps))
    sched = get_scheduler("linear", optimizer=opt, num_warmup_steps=warmup, num_training_steps=total_steps)
    meta.update(total_optimizer_steps=total_steps, warmup_steps_effective=warmup, effective_batch=micro * args.grad_accum,
                n_train=len(enc_tr))
    log.info(f"steps/epoch={steps_per_epoch} total={total_steps} warmup={warmup} effective_batch={micro * args.grad_accum}")

    curve, best = [], dict(total_acc=-1.0, step=None)
    step, seen, t_start = 0, 0, time.time()
    pad_id = tok.pad_token_id
    loss_acc = 0.0
    done = False
    for ep in range(args.epochs):
        lengths = [len(e) for e in enc_tr]
        batches = (length_grouped_batches(lengths, micro, args.seed + ep) if args.group_by_length
                   else random_batches(len(enc_tr), micro, args.seed + ep))
        for bi, ids in enumerate(batches):
            x, m = collate(enc_tr, ids, pad_id, args.max_length if args.pad_to_max else None)
            y = torch.tensor([y_tr[i] for i in ids])
            _, loss = model(x.to(device), m.to(device), y.to(device))
            (loss / args.grad_accum).backward()
            loss_acc += loss.item() / args.grad_accum
            seen += len(ids)
            last_micro = bi == len(batches) - 1
            if (bi + 1) % args.grad_accum == 0 or last_micro:
                opt.step()
                sched.step()
                opt.zero_grad(set_to_none=True)
                step += 1
                rec = dict(step=step, epoch=ep, loss=loss_acc, lr=sched.get_last_lr()[0], samples_seen=seen,
                           elapsed_s=time.time() - t_start)
                loss_acc = 0.0
                if step % args.log_every == 0:
                    rate = seen / (time.time() - t_start)
                    eta = (total_steps - step) * micro * args.grad_accum / max(rate, 1e-9)
                    log.info(f"ep {ep} step {step}/{total_steps} loss {rec['loss']:.4f} lr {rec['lr']:.2e} "
                             f"{rate:.2f} samples/s ETA {eta / 60:.1f} min")
                if step % args.eval_every == 0 or step == total_steps or (last_micro and ep == args.epochs - 1):
                    v = eval_valid(model, enc_va, y_va, pad_id, device)
                    rec.update({f"valid_{k}": val for k, val in v.items()})
                    log.info(f"  valid @ step {step}: {v}")
                    if v["total_acc"] > best["total_acc"]:  # strict '>' as in the official code
                        best = dict(v, step=step)
                        torch.save(model.state_dict(), out / "best_model.pt")
                        log.info(f"  new best -> {out / 'best_model.pt'}")
                curve.append(rec)
                if step >= total_steps:
                    done = True
                    break
        if done:
            break
    torch.save(model.state_dict(), out / "last_model.pt")
    meta.update(best_valid=best, train_time_min=(time.time() - t_start) / 60, finished=time.strftime("%Y-%m-%d %H:%M:%S"),
                exceeded_official_save_thres=best["total_acc"] > cfg["training"]["save_thres"])
    pd.DataFrame(curve).to_csv(out / "training_curve.csv", index=False)
    write_json(meta, out / "meta.json")
    log.info(f"finished in {meta['train_time_min']:.1f} min; best valid {best}")
    return meta


def build_parser():
    cfg = load_config()
    rs = cfg["reduced_scale"]
    ap = argparse.ArgumentParser()
    ap.add_argument("--train_file", default=str(RAW / "train.json"))
    ap.add_argument("--valid_file", default=str(RAW / "valid.json"))
    ap.add_argument("--out_dir", default=str(CKPT / "run"))
    ap.add_argument("--init_from", default=None)
    ap.add_argument("--epochs", type=int, default=rs["epochs"])
    ap.add_argument("--micro_batch_size", type=int, default=rs["micro_batch_size"])
    ap.add_argument("--grad_accum", type=int, default=rs["grad_accum"])
    ap.add_argument("--lr", type=float, default=cfg["training"]["lr"])
    ap.add_argument("--max_length", type=int, default=rs["max_length"])
    ap.add_argument("--warmup_steps", type=int, default=None)
    ap.add_argument("--warmup_ratio", type=float, default=rs["warmup_ratio"])
    ap.add_argument("--eval_every", type=int, default=rs["eval_every_steps"])
    ap.add_argument("--log_every", type=int, default=10)
    ap.add_argument("--seed", type=int, default=cfg["project"]["seed"])
    ap.add_argument("--group_by_length", action=argparse.BooleanOptionalAction, default=rs["group_by_length"])
    ap.add_argument("--pad_to_max", action="store_true", help="official behaviour: pad every sample to max_length")
    ap.add_argument("--max_steps", type=int, default=None)
    ap.add_argument("--max_train_samples", type=int, default=None)
    return ap


if __name__ == "__main__":
    train(build_parser().parse_args())
