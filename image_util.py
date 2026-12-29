"""图像处理公共工具：统一 Pillow 载入、重采样选择与缩略图编码。"""

import base64
import io
import mimetypes
import os

MAX_IMAGE_BYTES = 16 * 1024 * 1024
ALLOWED_IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}


def get_lanczos_resample(image_module):
    """兼容 Pillow 9/10+ Resampling 枚举的 LANCZOS 重采样滤波器。"""
    return getattr(
        getattr(image_module, 'Resampling', image_module),
        'LANCZOS',
        image_module.BICUBIC,
    )


def open_normalized_image(path: str):
    """读取图片并规范化为 RGB / RGBA 模式，返回 (PIL.Image, ImageModule)。"""
    from PIL import Image

    try:
        img = Image.open(path)
        img.load()
    except Exception as exc:
        raise ValueError(f"无法读取图片或图片格式不受支持: {path}") from exc

    if img.mode not in ('RGB', 'RGBA'):
        img = img.convert('RGBA')
    return img, Image


def image_to_thumbnail_data_url(path: str, max_size: int = 96) -> str:
    """将本地图片编码为 WebP 缩略图 data URL；Pillow 不可用时回退小文件直传。"""
    if not path or not os.path.isfile(path):
        return ''
    try:
        st = os.stat(path)
        if st.st_size > MAX_IMAGE_BYTES:
            return ''
        try:
            img, image_mod = open_normalized_image(path)
            with img:
                img.thumbnail((max_size, max_size), resample=get_lanczos_resample(image_mod))
                buf = io.BytesIO()
                img.save(buf, format='WEBP', quality=82)
                b64 = base64.b64encode(buf.getvalue()).decode('ascii')
                return f'data:image/webp;base64,{b64}'
        except Exception:
            if st.st_size <= 512 * 1024:
                mime, _ = mimetypes.guess_type(path)
                if not mime or not mime.startswith('image/'):
                    mime = 'image/png'
                with open(path, 'rb') as f:
                    b64 = base64.b64encode(f.read()).decode('ascii')
                return f'data:{mime};base64,{b64}'
            return ''
    except Exception:
        return ''
