import google.generativeai as genai
from app.config import settings

# Configure with your API key
genai.configure(api_key=settings.gemini_api_key)

print("🔍 Listing all available Gemini models:\n")
print("="*80)

for model in genai.list_models():
    if 'generateContent' in model.supported_generation_methods:
        print(f"\n✅ Model: {model.name}")
        print(f"   Display Name: {model.display_name}")
        print(f"   Description: {model.description[:100] if model.description else 'N/A'}...")
        print(f"   Supported methods: {model.supported_generation_methods}")

print("\n" + "="*80)
print("\n💡 Use one of the model names above in your code")
