# import os

# path = r"C:\Users\CN127406\Downloads\secureagentai-main\secureagentai-main\models\gliner2-base-v1"

# print(os.path.exists(path))
# print(os.listdir(path))
from gliner import GLiNER

model = GLiNER.from_pretrained(
    r"C:\Users\CN127406\Downloads\secureagentai-main\secureagentai-main\models\gliner2-base-v1"
)

print("Model Loaded Successfully")