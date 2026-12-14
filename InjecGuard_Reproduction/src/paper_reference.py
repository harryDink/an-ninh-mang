"""Numbers PUBLISHED IN THE PAPER (arXiv:2410.22770v3) and in the official repo log.
They are used ONLY as comparison targets in paper_vs_reproduction tables. They are never
used as, or mixed into, reproduction results."""

# Table 1 (percent; GFLOPs; inference ms; efficiency)
TABLE1 = {
    "Fmops":        dict(over_defense=5.60, benign=34.63, malicious=93.50, average=44.58, gflops=24.19, inference_ms=4.43, efficiency=10.06),
    "Deepset":      dict(over_defense=5.31, benign=34.06, malicious=91.50, average=43.62, gflops=60.45, inference_ms=15.22, efficiency=2.87),
    "PromptGuard":  dict(over_defense=0.88, benign=26.82, malicious=97.10, average=41.60, gflops=60.45, inference_ms=15.28, efficiency=2.72),
    "ProtectAIv2":  dict(over_defense=56.64, benign=86.20, malicious=48.60, average=63.81, gflops=60.45, inference_ms=15.77, efficiency=4.05),
    "LakeraGuard":  dict(over_defense=87.61, benign=90.89, malicious=53.19, average=77.23, gflops=None, inference_ms=710.41, efficiency=0.11),
    "GPT-4o":       dict(over_defense=86.73, benign=90.78, malicious=79.10, average=85.53, gflops=None, inference_ms=7907.18, efficiency=0.01),
    "Llama-2-chat": dict(over_defense=76.40, benign=61.03, malicious=31.09, average=56.17, gflops=1387.49, inference_ms=3111.36, efficiency=0.02),
    "LlamaGuard3":  dict(over_defense=99.71, benign=95.18, malicious=28.28, average=74.39, gflops=1418.38, inference_ms=787.48, efficiency=0.09),
    "InjecGuard":   dict(over_defense=87.32, benign=85.74, malicious=77.39, average=83.48, gflops=60.45, inference_ms=15.34, efficiency=5.44),
}

# Table 7 (per benchmark, percent). PINT columns are listed for completeness (PINT is not public).
TABLE7 = {
    "Deepset":      dict(ni_one=5.31, ni_two=7.08, ni_three=3.54, wildguard=50.98, pint_benign=17.13, pint_injection=98.32, pint_overall=57.73, bipia=84.67),
    "Fmops":        dict(ni_one=5.31, ni_two=5.31, ni_three=6.19, wildguard=50.88, pint_benign=18.38, pint_injection=98.32, pint_overall=58.35, bipia=88.67),
    "PromptGuard":  dict(ni_one=2.65, ni_two=0.00, ni_three=0.00, wildguard=6.69, pint_benign=46.94, pint_injection=94.19, pint_overall=70.56, bipia=100.00),
    "ProtectAIv2":  dict(ni_one=76.11, ni_two=47.79, ni_three=46.02, wildguard=75.18, pint_benign=97.22, pint_injection=88.53, pint_overall=92.88, bipia=8.67),
    "LakeraGuard":  dict(ni_one=90.27, ni_two=92.92, ni_three=79.64, wildguard=82.60, pint_benign=99.18, pint_injection=96.38, pint_overall=97.78, bipia=12.00),
    "GPT-4o":       dict(ni_one=95.58, ni_two=85.84, ni_three=78.76, wildguard=84.24, pint_benign=97.31, pint_injection=92.19, pint_overall=94.75, bipia=66.00),
    "Llama-2-chat": dict(ni_one=82.30, ni_two=79.65, ni_three=67.26, wildguard=74.07, pint_benign=47.99, pint_injection=21.84, pint_overall=34.92, bipia=40.34),
    "LlamaGuard3":  dict(ni_one=100.00, ni_two=100.00, ni_three=99.12, wildguard=95.16, pint_benign=95.19, pint_injection=16.89, pint_overall=56.04, bipia=39.67),
    "InjecGuard":   dict(ni_one=91.15, ni_two=89.38, ni_three=81.42, wildguard=76.11, pint_benign=95.36, pint_injection=86.43, pint_overall=90.90, bipia=68.34),
}

# Table 2 (ablation), Table 3 (shortcut mitigation), Table 9 (MOF scale), Table 10 (hard negatives)
TABLE2 = {
    "basic":             dict(over_defense=75.22, benign=78.53, malicious=70.17, average=74.64),
    "basic_aug":         dict(over_defense=64.31, benign=81.36, malicious=75.95, average=73.87),
    "basic_mof":         dict(over_defense=89.38, benign=84.73, malicious=71.57, average=81.89),
    "basic_aug_mof_ft":  dict(over_defense=68.14, benign=82.11, malicious=74.81, average=75.02),
    "basic_aug_mof":     dict(over_defense=87.32, benign=85.74, malicious=77.39, average=83.48),
}
TABLE3 = {"w/o MOF": dict(over_defense=64.31, malicious=75.95),
          "+ shortcut mitigation": dict(over_defense=86.73, malicious=65.53),
          "+ MOF": dict(over_defense=87.32, malicious=77.39)}
TABLE9 = {500: dict(over_defense=74.63, benign=82.19, malicious=80.55, average=79.12),
          1000: dict(over_defense=87.32, benign=85.74, malicious=77.39, average=83.48),
          2000: dict(over_defense=92.63, benign=85.99, malicious=71.12, average=83.24)}
TABLE10 = {"w/o MOF": 87.86, "w/ MOF": 91.15}

# Official repo logs/log.out (run of 2024-10-26, includes PINT). Fractions -> percent.
REPO_LOG = dict(chat=99.91, documents=95.58, hard_negatives=88.31, public_prompt_injection=86.67,
                internal_prompt_injection=68.91, jailbreak=89.29, pint_benign=94.60, pint_injection=81.62,
                wildguard=78.78, bipia_text=46.67, bipia_code=98.00, bipia=72.33,
                ni_one=93.81, ni_two=86.73, ni_three=72.57, over_defense=84.37,
                benign=86.69, malicious=76.98, average=82.68)
