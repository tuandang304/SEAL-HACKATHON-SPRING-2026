# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "torch",
#     "transformers>=4.45.0",
#     "pillow",
#     "accelerate",
#     "mineru-vl-utils @ git+https://github.com/opendatalab/mineru-vl-utils.git",
# ]
# ///

import sys
import torch
import warnings
from PIL import Image
from transformers import AutoProcessor, Qwen2VLForConditionalGeneration
from mineru_vl_utils import MinerUClient
from mineru_vl_utils.post_process import json2md
import urllib.request
import tempfile
import os

warnings.filterwarnings("ignore")

def main():
    print("🚀 [UV Script] Khởi động Test Pipeline cho MinerU2.5-Pro")
    
    # 1. Xác định ảnh đầu vào
    if len(sys.argv) > 1:
        image_path = sys.argv[1]
        print(f"📸 Đang tải ảnh từ đường dẫn Local: {image_path}")
    else:
        print("📥 Không tìm thấy tham số đường dẫn ảnh. Mặc định tải 1 ảnh hóa đơn mẫu từ Internet...")
        img_url = "https://templates.invoicehome.com/invoice-template-us-neat-750px.png"
        tmp_img = os.path.join(tempfile.gettempdir(), "test_mineru_invoice.png")
        urllib.request.urlretrieve(img_url, tmp_img)
        image_path = tmp_img
        print(f"✓ Đã lưu ảnh mẫu tại {image_path}")

    # 2. Load Model Qwen2-VL 1.2B (Ngốn ~2.3GB RAM)
    print("🧠 Bắt đầu tải và load trọng số Model (lần đầu sẽ mất thời gian download)...")
    model = Qwen2VLForConditionalGeneration.from_pretrained(
        "opendatalab/MinerU2.5-Pro-2604-1.2B",
        torch_dtype=torch.float16,
        device_map="auto"
    )
    processor = AutoProcessor.from_pretrained(
        "opendatalab/MinerU2.5-Pro-2604-1.2B",
        use_fast=True
    )

    # Monkey Patch khắc phục lỗi transformers config phiên bản mới nhất
    if not hasattr(model.config, 'max_position_embeddings'):
        model.config.max_position_embeddings = 32768

    # 3. Khởi tạo Client của MinerU
    client = MinerUClient(
        backend="transformers",
        model=model,
        processor=processor,
        image_analysis=False
    )
    print("✅ Model đã được Load thành công!")

    # 4. Trích xuất Layout & OCR
    print(f"🔍 Bắt đầu bóc tách Dữ Liệu cho file: {image_path}")
    image = Image.open(image_path)
    # image.show() # Tắt show đi nếu bạn chạy trên Linux server non-GUI

    # Extractor
    res = client.two_step_extract(image)

    # 5. Phân tích kết quả
    print("\n" + "="*50)
    print("📝 KẾT QUẢ ĐÃ ĐƯỢC PARSE THÀNH MARKDOWN:")
    print("="*50)
    md_res = json2md(res)
    print(md_res)
    print("="*50)
    print("🎉 Hoàn tất quá trình test!")

if __name__ == "__main__":
    main()
