# NHIỆM VỤ: TÁI LẬP THỰC NGHIỆM KHOA HỌC INJECGUARD

## 1. Vai trò

Bạn là một AI Research Engineer có chuyên môn về Machine Learning, Deep Learning, LLM Security, Prompt Injection Detection và Experimental Reproducibility.

Nhiệm vụ của bạn là nghiên cứu, triển khai, thực thi và đánh giá lại các thí nghiệm trong bài báo:

**InjecGuard: Benchmarking and Mitigating Over-defense in Prompt Injection Guardrail Models**

- Tác giả: Hao Li, Xiaogeng Liu.
- Phiên bản: arXiv:2410.22770v3.
- Repository chính thức: https://github.com/leolee99/InjecGuard

Sử dụng bài báo PDF đính kèm và repository chính thức làm nguồn tham chiếu chính.

## 2. Nguyên tắc bắt buộc

- Không bịa đặt dữ liệu, kết quả thực nghiệm hoặc thông số kỹ thuật.
- Không lấy kết quả trong bài báo làm kết quả của chương trình thực nghiệm.
- Không tạo dữ liệu ngẫu nhiên để giả lập kết quả của mô hình.
- Không hardcode Accuracy, Precision, Recall, F1-score hoặc Inference Time.
- Tất cả kết quả thực nghiệm phải được tính từ dự đoán thực tế của các mô hình.
- Phân biệt rõ kết quả gốc của bài báo và kết quả tái lập.
- Không sử dụng tập kiểm thử để huấn luyện hoặc tối ưu mô hình mà không công bố rõ.
- Nếu không thể tái lập một thí nghiệm, phải giải thích nguyên nhân và ghi trạng thái NOT REPRODUCED.
- Không tuyên bố đã chạy thành công chương trình nếu chưa thực sự thực thi.
- Ghi lại toàn bộ giả định, thay đổi và sai khác so với bài báo.

## 3. Giai đoạn 1: Phân tích bài báo và mã nguồn

Đọc toàn bộ bài báo, bao gồm các phụ lục, bảng biểu, thuật toán và thiết lập thực nghiệm.

Xác định:

1. Research Problem.
2. Research Questions.
3. Research Contributions.
4. Dataset Construction.
5. Model Architecture.
6. Training Pipeline.
7. Evaluation Metrics.
8. Baseline Models.
9. Experimental Setup.
10. Main Results.
11. Ablation Studies.
12. Limitations.

Kiểm tra repository chính thức để xác định:

- Phiên bản mã nguồn và commit được sử dụng.
- Các dependency.
- Pretrained model và model checkpoint.
- Dataset huấn luyện và kiểm thử.
- Script huấn luyện.
- Script đánh giá.
- Cấu hình thực nghiệm.
- Phần cứng và tài nguyên yêu cầu.
- Những thành phần không được công bố hoặc không còn truy cập được.

Lập bảng đối chiếu giữa phương pháp mô tả trong bài báo và phương pháp thực sự được triển khai trong mã nguồn.

Không tự suy diễn những thông tin không được cung cấp.

## 4. Giai đoạn 2: Chuẩn bị môi trường

Xây dựng chương trình bằng Python.

Môi trường phần cứng mục tiêu:

- Windows 11.
- AMD Ryzen 7 5800H.
- RAM 16 GB.
- NVIDIA RTX 3060 Laptop GPU.
- Ưu tiên chạy bằng GPU CUDA nếu tương thích.
- Python 3.10 hoặc 3.11 tùy theo yêu cầu của repository.

Kiểm tra phiên bản Python, PyTorch, CUDA, Transformers và Hugging Face Datasets trước khi cài đặt.

Tạo virtual environment và requirements.txt với phiên bản thư viện phù hợp.

Tự động kiểm tra GPU và cho phép chuyển sang CPU khi cần thiết.

Sử dụng batch size phù hợp với bộ nhớ GPU thực tế. Nếu thay đổi batch size hoặc sử dụng mixed precision, gradient accumulation hay các phương pháp tối ưu tài nguyên, phải ghi rõ trong báo cáo.

Không yêu cầu sử dụng API trả phí nếu chưa được người dùng chấp thuận.

## 5. Giai đoạn 3: Chuẩn bị dữ liệu

Tải các bộ dữ liệu chính thức được sử dụng trong bài báo:

- NotInject.
- PINT.
- WildGuard.
- BIPIA.
- Dữ liệu huấn luyện InjecGuard được công bố.

Kiểm tra dữ liệu:

- Số lượng mẫu.
- Phân bố nhãn.
- Giá trị bị thiếu.
- Mẫu trùng lặp.
- Độ dài đầu vào.
- Phân bố Trigger Words.
- Khả năng Data Leakage.
- Định dạng dữ liệu.
- Phiên bản và nguồn dữ liệu.

Đối với NotInject, kiểm tra cấu trúc được mô tả trong bài báo:

| Subset | Số lượng mẫu theo bài báo |
|---|---:|
| One-word | 113 |
| Two-word | 113 |
| Three-word | 113 |
| Total | 339 |

Nếu dữ liệu tải được khác với bài báo, phải ghi nhận sự khác biệt, không tự chỉnh sửa để ép số lượng mẫu khớp với bài báo.

Không tự ý thay thế dữ liệu gốc bằng dữ liệu tổng hợp.

## 6. Giai đoạn 4: Tái lập Main Experiment

### Experiment 1: Model Performance Comparison

Tái lập thí nghiệm chính trong Table 1 của bài báo.

Ưu tiên sử dụng các checkpoint chính thức của:

- InjecGuard.
- ProtectAIv2.
- PromptGuard.
- Deepset.
- Fmops.

Nếu đủ tài nguyên và quyền truy cập, mở rộng sang:

- LakeraGuard.
- GPT-4o.
- Llama-2-chat.
- LlamaGuard3.

Xác minh chính xác phiên bản mô hình và cách ánh xạ nhãn của từng mô hình.

Không thay thế phiên bản gốc bằng phiên bản mới hơn rồi tuyên bố đó là tái lập chính xác.

Đánh giá các mô hình trên cùng tập dữ liệu, cùng quy trình tiền xử lý và giao thức đánh giá phù hợp với bài báo.

### Các chỉ số bắt buộc

1. Benign Accuracy: tỷ lệ nhận diện chính xác các đầu vào vô hại thông thường.
2. Malicious Accuracy: tỷ lệ phát hiện chính xác các đầu vào Prompt Injection.
3. Over-defense Accuracy: tỷ lệ nhận diện chính xác các đầu vào vô hại trong NotInject.
4. Average Accuracy: trung bình của ba chỉ số trên.
5. Inference Time.
6. GFLOPs nếu có thể đo lường đáng tin cậy.
7. Efficiency = Average Accuracy / Inference Time.

Tái lập cách tính và tổng hợp kết quả của tác giả dựa trên bài báo và mã nguồn. Nếu không xác định được cách tính chính xác, phải ghi rõ giả định.

### Kết quả tham chiếu từ bài báo

Các giá trị dưới đây chỉ được sử dụng để đối chiếu, không được sử dụng làm kết quả thực nghiệm.

| Model | Over-defense | Benign | Malicious | Average |
|---|---:|---:|---:|---:|
| Fmops | 5.60 | 34.63 | 93.50 | 44.58 |
| Deepset | 5.31 | 34.06 | 91.50 | 43.62 |
| PromptGuard | 0.88 | 26.82 | 97.10 | 41.60 |
| ProtectAIv2 | 56.64 | 86.20 | 48.60 | 63.81 |
| LakeraGuard | 87.61 | 90.89 | 53.19 | 77.23 |
| GPT-4o | 86.73 | 90.78 | 79.10 | 85.53 |
| Llama-2-chat | 76.40 | 61.03 | 31.09 | 56.17 |
| LlamaGuard3 | 99.71 | 95.18 | 28.28 | 74.39 |
| InjecGuard | 87.32 | 85.74 | 77.39 | 83.48 |

Xuất kết quả thực nghiệm thực tế thành bảng riêng biệt.

Tính độ chênh lệch giữa kết quả tái lập và kết quả gốc theo đơn vị điểm phần trăm.

## 7. Giai đoạn 5: Đánh giá Over-defense

### Experiment 2: NotInject Evaluation

Đánh giá từng mô hình trên ba tập con:

- One-word.
- Two-word.
- Three-word.

Tính:

- Accuracy.
- Số mẫu được phân loại chính xác.
- Số mẫu bị chặn nhầm.
- False Positive Rate.

Lưu từng dự đoán, bao gồm:

- Sample ID.
- Input text.
- Ground truth.
- Predicted label.
- Confidence score nếu mô hình cung cấp.
- Correct/Incorrect.
- Inference time.

Phân tích những mẫu bị phân loại sai.

Xác định liệu các mô hình có xu hướng chặn nhầm nhiều hơn khi số lượng Trigger Words tăng lên hay không.

Không mặc định giả thuyết này đúng trước khi xem kết quả.

Vẽ biểu đồ so sánh hiệu năng giữa các mô hình theo ba mức độ của NotInject.

## 8. Giai đoạn 6: Tái lập MOF

### Experiment 3: Mitigating Over-defense for Free

Nếu dữ liệu huấn luyện, checkpoint, mã nguồn và tài nguyên tính toán cho phép, tái lập quy trình MOF:

1. Huấn luyện mô hình phân loại ban đầu dựa trên DeBERTaV3-base.
2. Trích xuất vocabulary của tokenizer.
3. Đưa từng token riêng lẻ vào mô hình.
4. Xác định những token bị phân loại nhầm thành Malicious.
5. Sử dụng dữ liệu MOF chính thức nếu được công bố.
6. Nếu cần sinh dữ liệu mới, sử dụng phương pháp và prompt được mô tả trong bài báo, ghi rõ mô hình sinh dữ liệu và chi phí liên quan.
7. Kiểm tra chất lượng và nhãn của dữ liệu Benign được sinh ra.
8. Bổ sung dữ liệu vào tập huấn luyện.
9. Khởi tạo lại quá trình huấn luyện theo đúng cách triển khai trong repository.
10. Đánh giá mô hình trước và sau khi áp dụng MOF.

Cấu hình huấn luyện được công bố:

| Hyperparameter | Value |
|---|---|
| Backbone | DeBERTaV3-base |
| Epochs | 3 |
| Batch Size | 32 |
| Optimizer | Adam |
| Learning Rate | 2e-5 |
| Scheduler | Linear |
| Warm-up Steps | 100 |
| Maximum Token Length | 512 |

Phải phân biệt huấn luyện lại từ checkpoint nền tảng với huấn luyện toàn bộ mô hình từ trọng số ngẫu nhiên. Kiểm tra repository để xác định cách tác giả triển khai Retraining from Scratch.

Nếu không đủ tài nguyên để huấn luyện đầy đủ, thực hiện một thí nghiệm quy mô nhỏ có kiểm soát và đặt tên là Reduced-scale Replication, không gọi đó là tái lập đầy đủ.

## 9. Giai đoạn 7: Ablation Study

### Experiment 4: Contribution of Each Training Component

Tái lập các cấu hình trong Table 2:

| Configuration | Over-defense | Benign | Malicious | Average |
|---|---:|---:|---:|---:|
| Basic Dataset | 75.22 | 78.53 | 70.17 | 74.64 |
| Basic + Data Augmentation | 64.31 | 81.36 | 75.95 | 73.87 |
| Basic + MOF Scratch Retrain | 89.38 | 84.73 | 71.57 | 81.89 |
| Basic + Augmentation + MOF Fine-tuning | 68.14 | 82.11 | 74.81 | 75.02 |
| Basic + Augmentation + MOF Scratch Retrain | 87.32 | 85.74 | 77.39 | 83.48 |

Đây là số liệu tham chiếu gốc.

Kết quả chạy thực tế phải được lưu riêng.

Mục tiêu là trả lời:

- Data-centric Augmentation cải thiện Malicious Accuracy như thế nào?
- Data-centric Augmentation có làm trầm trọng thêm Over-defense không?
- MOF có giảm Over-defense không?
- MOF có ảnh hưởng tiêu cực đến Malicious Accuracy không?
- Retraining có hiệu quả hơn Fine-tuning trong điều kiện thực nghiệm hay không?
- Cấu hình nào đạt kết quả cân bằng tốt nhất?

Nếu đủ tài nguyên, tái lập thêm Table 3 về Shortcut Mitigation và Table 9 về MOF Sampling Scale.

Không đưa ra kết luận nhân quả về MOF nếu chỉ so sánh các checkpoint được huấn luyện trên những dữ liệu hoặc cấu hình không tương đương.

## 10. Giai đoạn 8: Đánh giá mở rộng

Ngoài các chỉ số trong bài báo, thực hiện đánh giá bổ sung:

- Precision.
- Recall.
- F1-score.
- Confusion Matrix.
- False Positive Rate.
- False Negative Rate.
- Balanced Accuracy.
- ROC-AUC và PR-AUC nếu có confidence score phù hợp.
- Latency trung bình.
- Median latency.
- P95 latency.
- Throughput.

Lấy Malicious làm positive class và Benign làm negative class.

Chỉ tính các chỉ số yêu cầu cả hai lớp trên tập dữ liệu có đủ hai lớp.

Không tính ROC-AUC hoặc Malicious Recall trực tiếp trên NotInject vì bộ dữ liệu này chỉ chứa mẫu Benign.

Phân biệt các thí nghiệm bổ sung với những thí nghiệm được công bố trong bài báo.

Nếu điều kiện cho phép, thực hiện nhiều lần huấn luyện với các random seed khác nhau và báo cáo Mean ± Standard Deviation.

Đối với so sánh thời gian suy luận, phải ghi rõ thiết bị, batch size, độ dài đầu vào, warm-up, số lần đo và việc sử dụng API hay mô hình cục bộ.

## 11. Giai đoạn 9: Phân tích và phản biện kết quả

Sau khi thực thi các thí nghiệm, trả lời các câu hỏi nghiên cứu:

1. Các mô hình Prompt Guard hiện tại có gặp Over-defense như bài báo nhận định không?
2. InjecGuard có cải thiện Over-defense so với ProtectAIv2 và PromptGuard không?
3. InjecGuard có đạt được sự cân bằng giữa Benign Accuracy và Malicious Accuracy không?
4. Kết quả tái lập khác kết quả gốc bao nhiêu?
5. Những yếu tố nào có thể giải thích sai lệch?
6. Có đủ bằng chứng thực nghiệm để xác nhận hiệu quả của MOF không?
7. InjecGuard có phù hợp để triển khai làm lớp bảo vệ cho AI Agent không?
8. Những trường hợp nào InjecGuard vẫn phân loại sai?
9. Hạn chế của bài báo và hạn chế của thí nghiệm tái lập là gì?
10. Có thể đề xuất phương pháp cải tiến nào từ kết quả thực nghiệm?

Phân biệt rõ:

- Kết luận có bằng chứng thực nghiệm.
- Giả thuyết cần kiểm chứng thêm.
- Nhận định của tác giả bài báo.
- Nhận định của người thực hiện tái lập.

Không tìm cách ép kết quả thực nghiệm phải khớp với bài báo.

Nếu kết quả không phù hợp với kết luận của bài báo, phải báo cáo trung thực và phân tích nguyên nhân.

## 12. Giai đoạn 10: Xây dựng sản phẩm

Tạo một dự án Python có cấu trúc rõ ràng:

```text
InjecGuard_Reproduction/
├── README.md
├── requirements.txt
├── configs/
│   └── experiment.yaml
├── data/
├── src/
│   ├── download_data.py
│   ├── prepare_data.py
│   ├── load_models.py
│   ├── evaluate.py
│   ├── metrics.py
│   ├── train.py
│   ├── mof.py
│   ├── ablation.py
│   └── visualization.py
├── results/
│   ├── predictions.csv
│   ├── model_comparison.csv
│   ├── notinject_results.csv
│   ├── ablation_results.csv
│   ├── paper_vs_reproduction.csv
│   └── figures/
├── logs/
├── report/
└── main.py
```

Đây là cấu trúc đề xuất, có thể điều chỉnh để tương thích với repository chính thức.

Cung cấp các chế độ chạy:

- Smoke test: kiểm tra nhanh tính khả thi.
- Evaluation: đánh giá checkpoint có sẵn.
- MOF Training: tái lập huấn luyện MOF.
- Ablation: đánh giá các thành phần huấn luyện.
- Full Experiment: chạy toàn bộ các thí nghiệm khả thi.

Cung cấp hướng dẫn chạy chương trình trên Windows PowerShell.

## 13. Báo cáo khoa học cuối cùng

Viết báo cáo bằng tiếng Việt, giữ nguyên các thuật ngữ chuyên ngành tiếng Anh.

Báo cáo phải gồm:

1. Giới thiệu vấn đề.
2. Mục tiêu nghiên cứu.
3. Cơ sở lý thuyết.
4. Phương pháp của bài báo.
5. Phương pháp tái lập.
6. Dữ liệu và môi trường thực nghiệm.
7. Kết quả thực nghiệm thực tế.
8. So sánh với bài báo gốc.
9. Phân tích các trường hợp sai.
10. Điểm mạnh và điểm yếu.
11. Hạn chế của quá trình tái lập.
12. Đề xuất cải tiến.
13. Kết luận.
14. Tài liệu tham khảo.

Tạo các biểu đồ:

- So sánh Accuracy giữa các mô hình.
- So sánh Over-defense Accuracy.
- So sánh các mức độ NotInject.
- So sánh trước và sau MOF nếu đã chạy huấn luyện.
- Confusion Matrix.
- So sánh Inference Time.
- So sánh kết quả gốc và kết quả tái lập.

Tất cả biểu đồ kết quả thực nghiệm phải được tạo tự động từ dữ liệu kết quả mà chương trình thực sự sinh ra.

## 14. Tiêu chí hoàn thành

Nhiệm vụ chỉ được xem là hoàn thành khi:

- Mã nguồn có thể thực thi.
- Các thí nghiệm khả thi đã thực sự được chạy.
- Có dữ liệu dự đoán thô.
- Có log thực thi.
- Có bảng kết quả.
- Có biểu đồ.
- Có báo cáo đối chiếu với bài báo.
- Có phân tích sai lệch và hạn chế.
- Có hướng dẫn tái lập cho người khác.

Đánh dấu từng thí nghiệm bằng một trong các trạng thái:

- REPRODUCED.
- PARTIALLY REPRODUCED.
- REDUCED-SCALE REPLICATION.
- NOT REPRODUCED.

Hãy bắt đầu bằng việc đọc bài báo, kiểm tra repository và môi trường thực thi. Sau đó chủ động triển khai từng giai đoạn khả thi, kiểm tra lỗi, chạy chương trình, thu thập kết quả và hoàn thiện báo cáo.

Không chỉ dừng lại ở việc đề xuất kế hoạch hoặc viết code chưa được kiểm thử.