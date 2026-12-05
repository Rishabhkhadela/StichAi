from io import BytesIO
from pathlib import Path
from PIL import Image
import pytest
from stitchai_engine import BackgroundMode,ImagePreprocessor,ImageValidationError,PreprocessConfig,load_image
def make(fmt="PNG",size=(20,12),mode="RGBA",color=(255,255,255,255),exif=None):
 im=Image.new(mode,size,color); out=BytesIO(); im.save(out,format=fmt,**({"exif":exif} if exif else {})); return out.getvalue()
def test_png_alpha():
 r=load_image(make(color=(220,10,20,0))); assert r.format.value=="PNG" and r.image.mode=="RGBA" and r.had_transparency and r.image.getpixel((0,0))[3]==0
def test_white_not_removed():
 r=load_image(make(mode="RGB",color=(255,255,255))); assert not r.had_transparency and r.image.getpixel((0,0))==(255,255,255,255)
def test_explicit_composite():
 r=load_image(make(color=(0,0,0,0)),PreprocessConfig(background_mode=BackgroundMode.COMPOSITE,background_color=(1,2,3))); assert r.image.getpixel((0,0))==(1,2,3,255)
def test_jpeg():
 r=ImagePreprocessor().process(make("JPEG",mode="RGB",color=(30,60,90))); assert r.format.value=="JPEG" and r.image.mode=="RGBA" and r.normalized_size==(20,12)
def test_limits():
 with pytest.raises(ImageValidationError,match="pixels"): load_image(make(),PreprocessConfig(max_pixels=100))
 with pytest.raises(ImageValidationError,match="file exceeds"): load_image(make(),PreprocessConfig(max_file_bytes=10))
@pytest.mark.parametrize("blob", [b"not image", bytes.fromhex("89504e470d0a1a0a") + b"truncated", bytes.fromhex("ffd8ff") + b"broken"])
def test_invalid(blob):
 with pytest.raises(ImageValidationError): load_image(blob)
def test_signature_mismatch():
 jpeg=make("JPEG",mode="RGB")
 with pytest.raises(ImageValidationError): load_image(bytes.fromhex("89504e470d0a1a0a")+jpeg[3:])
def test_exif():
 ex=Image.Exif(); ex[274]=6; r=load_image(make("JPEG",(10,20),"RGB",(255,0,0),ex)); assert r.original_size==(10,20) and r.normalized_size==(20,10) and r.exif_orientation_applied
def test_denoise_config():
 assert load_image(make(),PreprocessConfig(denoise_radius=1)).denoise_radius==1
 with pytest.raises(ValueError): PreprocessConfig(denoise_radius=11)

def test_synthetic_files_load_from_dataset():
    root = Path(__file__).resolve().parents[1] / "datasets" / "synthetic"
    assert load_image(root / "synthetic_logo_transparent.png").had_transparency
    assert load_image(root / "synthetic_logo.jpg").format.value == "JPEG"

def test_pillow_decompression_bomb_is_normalized(monkeypatch):
    from PIL import Image as PillowImage
    monkeypatch.setattr(PillowImage, "MAX_IMAGE_PIXELS", 100)
    payload = make("PNG", size=(20, 20), mode="RGB", color=(2, 3, 4))
    with pytest.raises(ImageValidationError, match="decompression safety limit"):
        load_image(payload)
