import os
import psycopg
from dotenv import load_dotenv
from langchain_huggingface import HuggingFaceEmbeddings

load_dotenv()

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    ext = conn.execute("SELECT extname FROM pg_extension WHERE extname='vector'").fetchone()
    print("pgvector :", ext)

emb = HuggingFaceEmbeddings(model_name=os.environ["EMBEDDING_MODEL"])
vec = emb.embed_query("backlog Scrum")
print("dimension du vecteur :", len(vec))