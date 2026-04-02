if __name__ == '__main__':
    llm_model_name = "llama3.1:8b-instruct-q8_0"
    from ollama import chat
    conversation = [
        {"role": "user", "content": "Hello! Are you awake?"}
    ]

    response = chat(model=llm_model_name, messages=conversation, options={'num_predict': 1000, 'keep_alive': 0})
    journal_evaluation_response = response['message']['content']
