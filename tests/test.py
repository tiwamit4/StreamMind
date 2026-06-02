import os
from dotenv import load_dotenv
from groq import Groq
from test_help import each_token, each_word, each_sentence, each_paragraph


load_dotenv()
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not GROQ_API_KEY:
    raise RuntimeError("GROQ_API_KEY is not set. Add it to .env or export it in your shell.")


def main():
    client = Groq(api_key=GROQ_API_KEY)

    completion = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {
                "role": "system",
                "content": "You are a helpful assistant.",
            },
            {
                "role": "user",
                "content": "what is importance of transformers in deep learning?",
            },
        ],
        temperature=1,
        max_tokens=1024,
        top_p=1,
        stream=True,
    )

    # stream = True
    # answer = ""
    # for chunk in completion:
    #     token = chunk.choices[0].delta.content
    #     if token:
    #         answer += token
    #         print(token, end="", flush=True)
    each_word(completion)

    #-------------------------
    # if stream = False,
    # answer = completion.choices[0].message.content
    # print(answer)

if __name__ == "__main__":
    main()
    

"""
"""Business logic for the StreamMind feature."""

import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not GROQ_API_KEY:
    raise RuntimeError("GROQ_API_KEY is not set. Add it to .env or export it in your shell.")


def main(question):
    client = Groq(api_key=GROQ_API_KEY)

    completion = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {
                "role": "system",
                "content": "You are a helpful assistant.",
            },
            {
                "role": "user",
                "content": question,
            },
        ],
        temperature=1,
        max_tokens=1024,
        top_p=1,
        # stream=False,
        stream=True,
    )

    # answer = completion.choices[0].message.content.strip()
    answer = ""
    for chunk in completion:
        if chunk.choices[0].delta.get("content"):
            answer += chunk.choices[0].delta.content

    return answer


if __name__ == "__main__":
    question = input("Enter a question for the assistant: ")
    print(main(question))

"""
