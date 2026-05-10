import os
from hashids import Hashids
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv('SECRET_KEY', '')

hashids = Hashids(salt=SECRET_KEY, min_length=6)

def encode_id(user_id: int) -> str:
    return hashids.encode(user_id)

def decode_id(hash_str: str) -> int | None:
    decoded = hashids.decode(hash_str)
    return decoded[0] if decoded else None