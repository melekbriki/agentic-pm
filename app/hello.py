import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()

llm = ChatGroq(model=os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"), temperature=0)

if __name__ == "__main__":
    reponse = llm.invoke("Explique en une phrase ce qu'est un backlog Scrum.")
    print(reponse.content)
    print("Tokens :", reponse.usage_metadata)