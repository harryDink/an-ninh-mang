#!/bin/bash
cd "C:/Users/Admin/Documents/an-ninh-mang/InjecGuard_Reproduction/src"
PY=../../.venv/Scripts/python.exe
until grep -qE "basic_aug_mof_ft_f0.1_s42-last\] evaluated|basic_aug_mof_ft_f0.1_s42\] best == last|Traceback" ../logs/ablation_stdout.log; do sleep 30; done
# wait for the ablation process itself to exit
until grep -q "over_defense" ../logs/ablation_stdout.log; do sleep 10; done
sleep 60
echo "=== MOF recheck start $(date)"
M=../checkpoints/ablation
$PY mof.py --models InjecGuard "local:$M/basic_f0.1_s42/last_model.pt" "local:$M/basic_aug_f0.1_s42/last_model.pt" "local:$M/basic_mof_f0.1_s42/last_model.pt" "local:$M/basic_aug_mof_f0.1_s42/last_model.pt" > ../logs/mof_stdout.log 2>&1
echo "=== MOF done $(date)"
$PY ablation.py --seeds 43 >> ../logs/ablation_s43_stdout.log 2>&1
echo "=== seed 43 done $(date)"
