"""Moteur local : aucune photo n'est envoyee a un service distant."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY', '1')
os.environ.setdefault('HF_HUB_DISABLE_SYMLINKS_WARNING', '1')
MODEL_ID = 'nitrosocke/Ghibli-Diffusion'
REVISION = '7600fd7'
MODEL_PATH = ROOT / 'modele'
NEGATIVE = ('blurry, distorted face, deformed, bad anatomy, extra eyes, '
            'extra limbs, text, watermark, low quality')


def prepare_image(path, resolution=512):
    """Respecte le cadrage : reduction et marges, sans decoupe du portrait."""
    from PIL import Image, ImageOps
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert('RGB')
    image.thumbnail((resolution, resolution), Image.Resampling.LANCZOS)
    width = max(64, (image.width + 7) // 8 * 8)
    height = max(64, (image.height + 7) // 8 * 8)
    canvas = Image.new('RGB', (width, height), image.getpixel((0, 0)))
    canvas.paste(image, ((width - image.width) // 2, (height - image.height) // 2))
    return canvas, (image.width, image.height), ((width - image.width) // 2, (height - image.height) // 2)


def download_model(status=print):
    from diffusers import StableDiffusionImg2ImgPipeline
    status('Telechargement du modele (plusieurs Go, une seule fois)...')
    pipe = StableDiffusionImg2ImgPipeline.from_pretrained(
        MODEL_ID, revision=REVISION, use_safetensors=True,
        cache_dir=str(ROOT / 'cache_telechargement'))
    pipe.save_pretrained(str(MODEL_PATH), safe_serialization=True)
    # Le marqueur est ecrit seulement apres sauvegarde complete.
    (MODEL_PATH / 'installation_complete.txt').write_text(
        MODEL_ID + '\nrevision=' + REVISION, encoding='utf-8')
    status('Modele installe. Le traitement peut fonctionner hors ligne.')


def encode_prompts(pipe, prompt):
    """Decoupe le texte pour eviter de perdre sa fin (limite CLIP)."""
    import torch
    tokenizer = pipe.tokenizer
    length = tokenizer.model_max_length
    capacity = length - 2
    positive = tokenizer(prompt, add_special_tokens=False).input_ids
    negative = tokenizer(NEGATIVE, add_special_tokens=False).input_ids
    count = max(1, (max(len(positive), len(negative)) + capacity - 1) // capacity)
    device = next(pipe.text_encoder.parameters()).device
    def encode(tokens):
        parts = []
        for index in range(count):
            chunk = tokens[index * capacity:(index + 1) * capacity]
            ids = [tokenizer.bos_token_id] + chunk + [tokenizer.eos_token_id]
            ids += [tokenizer.pad_token_id] * (length - len(ids))
            tensor = torch.tensor([ids], dtype=torch.long, device=device)
            parts.append(pipe.text_encoder(tensor)[0])
        return torch.cat(parts, dim=1)
    return encode(positive), encode(negative)


class MangaEngine:
    def __init__(self, cpu=False):
        self.cpu = cpu
        self.pipe = None
        self.stage = 'load'
        self.device_name = 'non détecté'

    def load(self, status=print):
        if self.pipe is not None:
            return
        if not (MODEL_PATH / 'installation_complete.txt').exists():
            raise RuntimeError('Modele absent. Lance windows/Installer_IA_locale.cmd.')
        import torch
        from diffusers import StableDiffusionImg2ImgPipeline, DDIMScheduler
        if self.cpu:
            device = torch.device('cpu')
            self.device_name = 'CPU'
            status('Chargement sur processeur (mode lent)...')
        else:
            import torch_directml
            if torch_directml.device_count() == 0:
                raise RuntimeError('Aucun GPU DirectML detecte. Verifie le pilote AMD.')
            device = torch_directml.device()
            self.device_name = torch_directml.device_name(0)
            status('GPU : ' + self.device_name)
        pipe = StableDiffusionImg2ImgPipeline.from_pretrained(
            str(MODEL_PATH), local_files_only=True,
            torch_dtype=torch.float32, use_safetensors=True)
        pipe.scheduler = DDIMScheduler.from_config(pipe.scheduler.config)
        # Le processeur d attention classique evite les kernels CUDA/SDPA.
        from diffusers.models.attention_processor import AttnProcessor
        pipe.unet.set_attn_processor(AttnProcessor())
        pipe.enable_attention_slicing('max')
        pipe.enable_vae_slicing()
        pipe.to(device)
        pipe.set_progress_bar_config(disable=True)
        self.pipe = pipe

    def transform(self, source, destination, prompt, status=print, *, resolution=512, steps=20):
        import time
        import torch
        self.stage = 'load'
        self.load(status)
        from PIL import Image, ImageOps
        self.stage = 'prepare'
        if type(resolution) is not int or resolution not in {256, 384, 512} or type(steps) is not int or not 8 <= steps <= 32:
            raise ValueError('Resolution ou nombre de pas local incorrect.')
        with Image.open(source) as original:
            original_size = ImageOps.exif_transpose(original).size
        image, content_size, offset = prepare_image(source, resolution)
        start = time.perf_counter()
        def progress(pipe, step, timestep, kwargs):
            status(f'Transformation : etape {step + 1}/{int(steps * 0.60)}')
            return kwargs
        # Le bruit est genere sur CPU : pas de generateur CUDA pour AMD.
        # DirectML 0.2.5 échoue avec inference_mode (issue Microsoft #602).
        # no_grad désactive les gradients sans créer de tenseurs d'inférence.
        with torch.no_grad():
            self.stage = 'encode'
            positive, negative = encode_prompts(self.pipe, prompt)
            self.stage = 'generate'
            result = self.pipe(
                prompt_embeds=positive, negative_prompt_embeds=negative, image=image,
                strength=0.60, num_inference_steps=steps, guidance_scale=7.0,
                generator=torch.Generator(device='cpu').manual_seed(42),
                callback_on_step_end=progress)
        if result.nsfw_content_detected and any(result.nsfw_content_detected):
            raise RuntimeError('Image bloquee par le filtre du modele. Essaie un autre portrait.')
        # Retirer seulement les marges techniques ajoutees, puis restituer les
        # dimensions exactes de l original (sans pretendre ajouter du detail).
        self.stage = 'save'
        left, top = offset
        width, height = content_size
        output = result.images[0].crop((left, top, left + width, top + height))
        output = output.resize(original_size, Image.Resampling.LANCZOS)
        output.save(destination)
        return time.perf_counter() - start
