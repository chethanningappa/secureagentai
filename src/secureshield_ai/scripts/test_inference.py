from secureshield_ai.workflows.inference_graph import app


result = app.invoke(
    {
        "document_text":
        """
        Name: John Doe

        Email: john@gmail.com

        Phone: 9876543210

        PAN: ABCDE1234F

        Policy Number:
        POL-2026-1001
        """
    }
)

print(result)
