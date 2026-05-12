import os
from dotenv import load_dotenv

# Load .env file
load_dotenv()

# Get API key
api_key = os.getenv("OPENAI_API_KEY")

print(f"API Key loaded: {api_key[:30]}...")  # Show first 30 chars
print(f"API Key length: {len(api_key)}")

if api_key and len(api_key) > 50:
    print("✅ API key looks valid")
    
    # Test OpenAI connection
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": "Say hello"}],
            max_tokens=10
        )
        print("✅ OpenAI connection successful!")
    except Exception as e:
        print(f"❌ OpenAI connection failed: {e}")
else:
    print("❌ API key is missing or invalid")
    