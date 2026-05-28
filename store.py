from dotenv import load_dotenv
from pinecone import Pinecone 
from pinecone import ServerlessSpec 
from helper import load_pdf_files, filter_to_minimal_docs, text_split, download_embeddings
from langchain_pinecone import PineconeVectorStore
import os

load_dotenv()

extracted_data=load_pdf_files(data='data/')
print("Data loaded successfully")
minimal_docs = filter_to_minimal_docs(extracted_data)
print("Minimal docs filtered successfully")
texts_chunk = text_split(minimal_docs)
print("Texts chunk split successfully")
emb = download_embeddings()
print("Embeddings downloaded successfully")


PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")

print(PINECONE_API_KEY)
pinecone_api_key = PINECONE_API_KEY

# initializing pinecone client
pc = Pinecone(api_key=pinecone_api_key)
print("Pinecone client initialized successfully")

# creating index
index_name = "medical-chatbot"

if not pc.has_index(index_name):
    pc.create_index(
        name = index_name,
        dimension=384,  # Dimension of the embeddings
        metric= "cosine",  # Cosine similarity
        spec=ServerlessSpec(cloud="aws", region="us-east-1")
    )
print("Index created successfully")

index = pc.Index(index_name)
print("Index initialized successfully")

docsearch = PineconeVectorStore.from_documents(
    documents=texts_chunk,
    embedding=emb,
    index_name=index_name
)
print("Document search initialized successfully")