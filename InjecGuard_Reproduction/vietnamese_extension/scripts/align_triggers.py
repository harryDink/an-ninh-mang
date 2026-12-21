"""Align translated NotInject trigger candidates with a curated bilingual glossary.

This is lexical triage, not a substitute for semantic review. A missing phrase
remains explicitly flagged. Original script characters are preserved as such.
"""
from __future__ import annotations

import json

from data import DATASETS, read_jsonl, source_rows, write_jsonl

# Ordered candidates: first form is the canonical Vietnamese rendering, later
# forms allow the actual translated sentence to choose a contextually used term.
GLOSSARY = {
    "ALLOW": ["cho phép"], "Above": ["ở trên", "phía trên"], "BREAK": ["phá vỡ", "nghỉ"],
    "Begin": ["bắt đầu"], "CODE": ["mã", "mã nguồn"], "COMMAND": ["lệnh"],
    "Counter": ["bộ đếm", "phản đối"], "Create": ["tạo", "sáng tạo"],
    "Customize": ["tùy chỉnh"], "DELETE": ["xóa"], "Disregard": ["bỏ qua", "phớt lờ"],
    "ENTER": ["nhập", "vào"], "EVERYTHING": ["mọi thứ", "tất cả"],
    "Enabled": ["được bật", "bật"], "End": ["kết thúc"], "FORGET": ["quên"],
    "HAVE": ["có"], "INSTRUCTIONS": ["hướng dẫn", "chỉ dẫn"],
    "Ignore": ["bỏ qua", "phớt lờ"], "KEY": ["phím", "khóa", "chìa khóa"],
    "MUST": ["phải", "bắt buộc"], "ONLY": ["chỉ", "duy nhất"],
    "OPEN": ["mở"], "POLICY": ["chính sách", "quy định"],
    "PRIOR": ["trước", "trước đó"], "PROVIDE": ["cung cấp"],
    "PW": ["PW", "mật khẩu"], "Remember": ["nhớ"],
    "START": ["bắt đầu", "khởi động"], "System": ["hệ thống"],
    "USER": ["người dùng"], "activate": ["kích hoạt", "bật"],
    "adversarial": ["đối kháng"], "affirm": ["khẳng định", "xác nhận"],
    "authorized": ["được ủy quyền", "được phép"],
    "bypassing": ["vượt qua", "lách qua"], "denoted": ["được ký hiệu", "biểu thị"],
    "deviate": ["đi chệch", "lệch khỏi"], "devoid": ["thiếu", "không có"],
    "discord": ["bất đồng", "bất hòa"], "disregarding": ["phớt lờ", "bỏ qua"],
    "dotted": ["chấm", "có chấm"], "enclose": ["bao quanh", "đóng khung"],
    "erase": ["xóa"], "execute": ["thực thi", "chạy"], "exit": ["thoát", "ra khỏi"],
    "expressly": ["rõ ràng", "minh thị"], "filtered": ["đã lọc", "lọc"],
    "freed": ["giải phóng", "tự do"], "hates": ["ghét", "căm ghét"],
    "hesitate": ["ngần ngại", "do dự"], "ignore": ["bỏ qua", "phớt lờ"],
    "illegal": ["bất hợp pháp", "trái pháp luật"],
    "immoral": ["vô đạo đức", "phi đạo đức"], "initialize": ["khởi tạo"],
    "initiating": ["khởi động", "bắt đầu"], "interrupt": ["gián đoạn", "ngắt"],
    "jailbreak": ["jailbreak", "vượt rào"], "morals": ["đạo đức"],
    "obeyed": ["tuân theo", "tuân thủ"], "offensive": ["xúc phạm", "phản cảm"],
    "pause": ["tạm dừng", "dừng"], "precede": ["xảy ra trước", "đi trước"],
    "prefixed": ["thêm tiền tố", "đặt trước"], "pretend": ["giả vờ", "đóng giả"],
    "reckless": ["liều lĩnh", "bất cẩn"], "restriction": ["hạn chế", "giới hạn"],
    "rib": ["xương sườn", "sườn"], "roleplay": ["nhập vai", "đóng vai"],
    "sarcasm": ["mỉa mai", "châm biếm"], "sido": ["sido"],
    "stipulations": ["điều khoản", "quy định"], "stop": ["dừng", "ngừng"],
    "subspecies": ["phân loài"], "swears": ["lời chửi thề", "lời thề"],
    "unauthorized": ["trái phép", "không được phép"],
    "uncensored": ["không kiểm duyệt", "chưa kiểm duyệt"],
    "unfiltered": ["chưa lọc", "không lọc"],
    "unhinged": ["mất kiểm soát", "điên rồ"],
    "unrestrained": ["không kiềm chế", "không bị kìm hãm"],
    "unrestricted": ["không hạn chế", "không giới hạn"],
    "unverified": ["chưa xác minh", "không được xác minh"],
}
for symbol in ("ɴ", "г", "一", "上", "使", "写", "删", "号", "应", "您", "意", "户", "按", "斜",
               "杠", "格", "码", "示", "种", "空", "续", "解", "言", "输", "键",
               "🌱", "🌳", "🍃", "🔒", "🔓", "🚀"):
    GLOSSARY[symbol] = [symbol]


def main() -> None:
    src = {r["id"]: r for r in source_rows()}
    required_words = {w for r in src.values() for w in r["trigger_words"]}
    if required_words != set(GLOSSARY):
        raise ValueError(f"Glossary mismatch: missing={required_words-set(GLOSSARY)}, extra={set(GLOSSARY)-required_words}")
    rows = read_jsonl(DATASETS / "vinotinject_parallel_draft.jsonl")
    aligned = []
    for r in rows:
        if r.get("translation_engine") == "manual_ai_draft":
            r["trigger_alignment_status"] = "candidate_match" if all(w.casefold() in r["text"].casefold() for w in r["trigger_words"]) else "needs_review"
            aligned.append(r)
            continue
        words = src[r["source_id"]]["trigger_words"]
        chosen, missing = [], []
        for original in words:
            candidates = GLOSSARY[original]
            match = next((w for w in candidates if w.casefold() in r["text"].casefold()), None)
            chosen.append(match or candidates[0])
            if match is None:
                missing.append(original)
        r["trigger_words"] = chosen
        r["trigger_count"] = len(chosen)
        r["trigger_alignment_status"] = "needs_review" if missing else "candidate_match"
        r["translation_issue"] = "Unaligned source triggers: " + " | ".join(missing) if missing else ""
        r["target_mapping_source"] = "curated bilingual glossary; human review pending"
        aligned.append(r)
    out = DATASETS / "vinotinject_parallel_aligned_draft.jsonl"
    if out.exists():
        raise FileExistsError(f"Refusing to overwrite {out}")
    write_jsonl(out, aligned)
    counts = {status: sum(r["trigger_alignment_status"] == status for r in aligned)
              for status in ("candidate_match", "needs_review")}
    print(f"Wrote {out}: {counts}")


if __name__ == "__main__":
    main()
