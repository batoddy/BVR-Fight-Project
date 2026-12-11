"""bvr-protocol: simülatör, kontrolcüler (C++, Python, RL) ve görüntüleyici arasındaki sözleşme.

Bu paket mantık içermez. İçerik:
  schemas/<sürüm>/  JSON Schema dosyaları (dilden bağımsız; C++ ve başka diller de aynı dosyaları kullanır)
  examples/<sürüm>/ örnek mesajlar (uyum testleri bunları okur)
Python için ince bir doğrulayıcı: validate_message / message_errors.
"""
import json
from functools import lru_cache
from importlib import resources

from jsonschema import Draft202012Validator

PROTOCOL_VERSIONS = ("3",)
MESSAGE_SCHEMA_FILE = "message.schema.json"


# Bir sürümün mesaj şeması (sözlük).
def load_message_schema(version="3"):
    schema = json.loads(resources.files(__package__).joinpath("schemas", f"v{version}", MESSAGE_SCHEMA_FILE)
                        .read_text(encoding="utf-8"))
    return schema


@lru_cache(maxsize=None)
def message_validator(version="3"):
    validator = Draft202012Validator(load_message_schema(version))
    return validator


# Mesajın şemaya uymayan yerleri: [(yol, açıklama)]. Boş liste: mesaj uyumlu.
# Zarfın kind alanına göre yalnız o mesaj türünün şemasına bakılır; böylece hata metni kısa ve yerinde olur.
def message_errors(message, version="3"):
    validator = message_validator(version)
    kind = message.get("kind") if (isinstance(message, dict)) else None
    kind_schema = validator.schema["$defs"].get(kind) if (isinstance(kind, str)) else None
    if (kind_schema is None):
        errors = [("kind", f"bilinmeyen mesaj türü: {kind!r}")]
    else:
        kind_validator = validator.evolve(schema={**kind_schema, "$defs": validator.schema["$defs"]})
        errors = [("/".join(str(part) for part in error.absolute_path) or "(kök)", error.message)
                  for error in sorted(kind_validator.iter_errors(message), key=lambda found: list(found.absolute_path))]
    return errors


# Uyumsuzsa ValueError; hata metninde ilk birkaç yer yazılır.
def validate_message(message, version="3"):
    errors = message_errors(message, version)
    if (errors):
        shown = "; ".join(f"{path}: {text}" for path, text in errors[:5])
        raise ValueError(f"Mesaj protokol v{version} şemasına uymuyor: {shown}")
