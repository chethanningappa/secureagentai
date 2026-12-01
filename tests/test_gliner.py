from gliner import GLiNER

print("Loading model...")

model = GLiNER.from_pretrained(
    "urchade/gliner_multi-v2.1"
)

print("Loaded successfully")