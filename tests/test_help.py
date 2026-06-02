def each_token(stream):
    print("Printing each token as it arrives:")
    i = 0
    for chunk in stream:
        token = chunk.choices[0].delta.content
        if token:
            # print(f"Token {i}: {token}")
            # i += 1
            print(token, end="", flush=True)

def each_word(stream):
    print("Printing each word as it arrives:")
    buffer = ""
    for chunk in stream:
        text = chunk.choices[0].delta.content
        if not text:
            continue

        buffer += text

        while " " in buffer:
            word, buffer = buffer.split(" ", 1)
            if word:
                print(word, flush=True)

    if buffer:
        print(buffer, flush=True)

def each_sentence(stream):
    print("Printing each sentence as it arrives:")

    i = 0
    buffer = ""

    for chunk in stream:
        text = chunk.choices[0].delta.content
        if not text:
            continue

        buffer += text

        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            print(line, flush=True)
            # print(f"Line {i}: {line}", flush=True)
            # i += 1

    if buffer:
        print(buffer, flush=True)

def each_paragraph(stream):
    print("Printing each paragraph as it arrives:")
    full_response = ""

    for chunk in stream:
        text = chunk.choices[0].delta.content
        if text:
            full_response += text

    print(full_response)