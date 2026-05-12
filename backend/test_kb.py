"""Test knowledge base directly"""

from knowledge.vector_store import get_knowledge_base

kb = get_knowledge_base()
stats = kb.get_stats()
print(f"📚 Knowledge Base Stats: {stats}")

# Test search for fees
print("\n🔍 Searching for 'fees 2025':")
results = kb.search("2025 fees", k=3)

for i, result in enumerate(results, 1):
    print(f"\n{i}. {result['title']} ({result['category']})")
    print(f"   Preview: {result['content'][:200]}...")

# Test search for computer science
print("\n🔍 Searching for 'computer science':")
results = kb.search("computer science", k=3)

for i, result in enumerate(results, 1):
    print(f"\n{i}. {result['title']} ({result['category']})")
    print(f"   Preview: {result['content'][:200]}...")