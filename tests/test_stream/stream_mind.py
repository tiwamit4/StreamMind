"""Business logic for the StreamMind feature."""

import os
from dotenv import load_dotenv
from groq import Groq
from fastapi import FastAPI

load_dotenv()

app = FastAPI()

class GroqService:
    def __init__(self):
        self.api_key = os.getenv("GROQ_API_KEY")

        if not self.api_key:
            raise RuntimeError(
                "GROQ_API_KEY is not set. Add it to .env or export it in your shell."
            )

        self.client = Groq(api_key=self.api_key)

    def ask_stream(self, question):
        completion = self.client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": question},
            ],
            temperature=1,
            max_tokens=1024,
            top_p=1,
            stream=True,
        )

        answer = ""

        for chunk in completion:
            token = chunk.choices[0].delta.content
            if token:
                answer += token
                print(token, end="", flush=True)

        print()
        return answer


#service = GroqService()
# answer = service.ask_stream("Tell me a joke")

# question = input("Press Enter to ask the model a question...")
# answer = service.ask_stream(question)

@app.post("/ask")
def ask(question: str):
    print(f"Received question: {question}")
    service = GroqService()
    answer = service.ask_stream(question)
    return {"answer": answer}