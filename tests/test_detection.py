from secureshield_ai.services.gliner_service import (
    GLiNERService
)

service = GLiNERService()

result = service.detect(
    """
    Name: John Doe
    PAN: ABCDE1234F
    Email: john@gmail.com
    """
)

print(result)