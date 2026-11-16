from services.api.config import Settings
s = Settings(_env_file=None)
print("Full resource map:", s.quran_tafsir_resource_map)