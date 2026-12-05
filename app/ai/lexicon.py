"""İki dilli (Türkçe/İngilizce) kavram sözlüğü.

İlanlar ve profil farklı dillerde olabildiği için eşleştirme kelime değil
kavram üzerinden yapılır: "bilgisayarlı görü", "computer vision" ve "OpenCV"
aynı `cv` kavramına işaret eder. Bulunan her kavram, gerekçede gösterilecek
Türkçe adıyla birlikte döner; eşleşme kararı açıklanabilir kalır.

Kalıplar `normalize_text` ile normalleştirilmiş metinde, kelime sınırlarıyla aranır.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from app.processors.normalizer import normalize_text


@dataclass(frozen=True)
class Concept:
    key: str
    label: str              # Türkçe gösterim adı
    patterns: tuple[str, ...]
    group: str              # "skill" (teknik) veya "domain" (alan/sektör)


CONCEPTS: tuple[Concept, ...] = (
    # --- Teknik yetkinlikler ---
    Concept("ai", "Yapay zekâ", ("yapay zeka", "artificial intelligence", "ai", "a i", "machine learning ai",
                                 "generative ai", "uretken yapay zeka", "genai"), "skill"),
    Concept("ml", "Makine öğrenmesi", ("makine ogrenmesi", "makine ogrenimi", "machine learning", "ml",
                                       "scikit learn", "sklearn", "xgboost", "tahmin modeli"), "skill"),
    Concept("dl", "Derin öğrenme", ("derin ogrenme", "deep learning", "sinir agi", "sinir aglari",
                                    "neural network", "neural networks", "pytorch", "tensorflow", "keras",
                                    "transformer", "cnn"), "skill"),
    Concept("cv", "Bilgisayarlı görü", ("bilgisayarli goru", "computer vision", "goruntu isleme", "image processing",
                                        "opencv", "yolo", "nesne tespiti", "object detection", "goruntu tanima",
                                        "image recognition", "segmentasyon", "segmentation", "vlm",
                                        "vision language"), "skill"),
    Concept("nlp", "Doğal dil işleme", ("dogal dil isleme", "natural language processing", "nlp", "metin madenciligi",
                                        "text mining", "konusma tanima", "speech recognition", "chatbot",
                                        "sohbet botu"), "skill"),
    Concept("llm", "Büyük dil modelleri", ("buyuk dil modeli", "buyuk dil modelleri", "large language model",
                                           "large language models", "llm", "llms", "gpt", "langchain",
                                           "langgraph", "prompt", "ai agent", "ai agents", "agentic", "ajan!", "ajanlar!", "yapay zeka ajan"),
            "skill"),
    Concept("rag", "RAG sistemleri", ("rag", "retrieval augmented", "vektor veritabani", "vector database",
                                      "embedding", "embeddings", "semantic search"), "skill"),
    Concept("data", "Veri bilimi", ("veri bilimi", "data science", "veri analizi", "data analysis", "data analytics",
                                    "veri analitigi", "datathon", "big data", "buyuk veri", "veri madenciligi",
                                    "data mining", "kaggle"), "skill"),
    Concept("python", "Python", ("python",), "skill"),
    Concept("software", "Yazılım geliştirme", ("yazilim", "software", "yazilim gelistirme", "software development",
                                               "programlama", "programming", "coding", "backend", "frontend",
                                               "full stack", "developer", "gelistirici"), "skill"),
    Concept("mobile", "Mobil uygulama", ("mobil!", "mobil uygulama", "mobile", "flutter", "android", "ios", "mobile app",
                                         "mobil uygulama"), "skill"),
    Concept("web", "Web geliştirme", ("web", "web development", "react", "javascript", "web uygulamasi",
                                      "web app"), "skill"),
    Concept("database", "Veritabanı", ("sql", "veritabani", "database", "databases", "postgresql", "mysql",
                                       "sqlite"), "skill"),
    Concept("cloud", "Bulut / DevOps", ("bulut", "cloud", "aws", "azure", "google cloud", "devops", "kubernetes",
                                        "docker"), "skill"),
    Concept("iot", "Gömülü sistemler / IoT", ("iot", "nesnelerin interneti", "internet of things", "gomulu",
                                              "embedded", "arduino", "raspberry", "sensor", "sensorler"), "skill"),
    Concept("blockchain", "Blokzincir", ("blokzincir", "blockchain", "web3", "kripto", "crypto", "akilli sozlesme",
                                         "smart contract"), "skill"),
    Concept("chip", "Çip / donanım tasarımı", ("cip", "chip", "yari iletken", "semiconductor", "fpga", "vlsi"),
            "skill"),
    Concept("arvr", "AR / VR", ("artirilmis gerceklik", "sanal gerceklik", "augmented reality", "virtual reality",
                                "ar vr", "xr", "metaverse"), "skill"),
    Concept("quantum", "Kuantum", ("kuantum", "quantum"), "skill"),
    # --- Alanlar / sektörler ---
    Concept("ai_safety", "Güvenilir / güvenli yapay zekâ", ("yapay zeka guvenligi", "ai safety", "guvenilir yapay zeka",
                                                            "trustworthy ai", "responsible ai", "sorumlu yapay zeka",
                                                            "llm guvenligi", "ai security", "risk yonetimi",
                                                            "risk management", "yapay zeka guvenilirligi",
                                                            "ai governance", "explainable ai", "aciklanabilir"),
            "domain"),
    Concept("cyber", "Siber güvenlik", ("siber guvenlik", "cybersecurity", "cyber security", "siber", "cyber",
                                        "guvenlik acigi", "ctf", "penetrasyon"), "domain"),
    Concept("robotics", "Robotik", ("robotik", "robotics", "robot", "robotlar", "robots", "insansiz", "unmanned",
                                    "otonom", "autonomous", "iha", "drone", "drones", "uav", "insansiz hava",
                                    "insansiz kara", "insansiz deniz", "ros"), "domain"),
    Concept("defense", "Savunma teknolojileri", ("savunma", "defense", "defence", "savunma sanayi", "balistik",
                                                 "hava savunma", "askeri", "military", "aselsan", "havelsan",
                                                 "tusas", "roketsan", "baykar", "celikkubbe", "savasan iha"),
            "domain"),
    Concept("space", "Uzay ve uydu", ("uzay", "space", "uydu", "satellite", "roket", "rocket", "model uydu",
                                      "havacilik", "aerospace", "aviation"), "domain"),
    Concept("sustain", "Sürdürülebilirlik", ("surdurulebilir", "surdurulebilirlik", "sustainability", "sustainable",
                                             "iklim", "climate", "yesil", "green", "karbon", "carbon", "cevre",
                                             "environment", "geri donusum", "recycling", "dongusel"), "domain"),
    Concept("smartcity", "Akıllı şehirler", ("akilli sehir", "akilli sehirler", "smart city", "smart cities",
                                             "kentsel", "urban", "belediye"), "domain"),
    Concept("mobility", "Ulaşım ve lojistik", ("lojistik", "logistics", "ulasim", "transportation", "mobility",
                                               "mobilite", "tedarik zinciri", "supply chain", "trafik", "traffic",
                                               "yol guvenligi", "otomotiv", "automotive", "elektrikli arac",
                                               "hyperloop", "rota optimizasyonu"), "domain"),
    Concept("agri", "Tarım teknolojileri", ("tarim", "agriculture", "agritech", "agtech", "tohum",
                                            "bitki", "gida", "food", "foods"), "domain"),
    Concept("health", "Sağlık teknolojileri", ("saglik", "health", "healthcare", "medikal", "medical",
                                               "biyoteknoloji", "biotechnology", "biotech", "ilac", "hastane"),
            "domain"),
    Concept("fintech", "Finansal teknolojiler", ("fintech", "finansal teknoloji", "finans", "finance",
                                                 "bankacilik", "banking", "odeme", "payment"), "domain"),
    Concept("energy", "Enerji", ("enerji", "energy", "yenilenebilir", "renewable", "gunes enerjisi", "solar",
                                 "batarya", "battery"), "domain"),
    Concept("education", "Eğitim teknolojileri", ("egitim teknolojileri", "edtech", "ogrenci asistani",
                                                  "ogrenme platformu", "learning platform"),
            "domain"),
    Concept("entre", "Girişimcilik", ("girisim", "girisimcilik", "startup", "start up", "entrepreneurship",
                                      "kulucka", "hizlandirma", "accelerator", "incubator", "yatirim", "investment",
                                      "is modeli", "business model", "ticarilestirme"), "domain"),
    Concept("research", "Akademik araştırma", ("arastirma", "research", "bilimsel", "scientific", "akademik",
                                               "academic", "makale", "paper", "laboratuvar", "laboratory"),
            "domain"),
    Concept("social", "Sosyal fayda", ("sosyal fayda", "social good", "social impact", "toplumsal", "insanlik yararina",
                                       "erisilebilirlik", "accessibility", "afet", "disaster"), "domain"),
    Concept("games", "Oyun teknolojileri", ("oyun", "game", "games", "gaming", "unity", "unreal"), "domain"),
)

_BY_KEY = {c.key: c for c in CONCEPTS}


SHORT = 4  # bu uzunluğa kadar kalıplar tam kelime (+ İngilizce çoğul "s") ister


def _alt(pattern: str) -> str | None:
    """Kalıbı regex'e çevirir. Uzun kalıplar Türkçe/İngilizce ekleri kabul eder
    ("girişim" → "girişimciler", "startup" → "startups"); kısa kısaltmalar ve '!'
    ile biten kalıplar yalnızca tam kelime eşleşir ("ai" ≠ "aidat", "mobil!" ≠ "mobilya")."""
    exact = pattern.endswith("!")
    norm = normalize_text(pattern.rstrip("!"))
    if not norm:
        return None
    if exact or len(norm) <= SHORT:
        return re.escape(norm) + r"s?(?![a-z0-9])"
    return re.escape(norm)


@lru_cache(maxsize=1)
def _compiled() -> tuple[tuple[Concept, re.Pattern], ...]:
    out = []
    for c in CONCEPTS:
        alts = sorted({a for a in (_alt(p) for p in c.patterns) if a}, key=len, reverse=True)
        out.append((c, re.compile(r"(?<![a-z0-9])(?:" + "|".join(alts) + ")")))
    return tuple(out)


def concept(key: str) -> Concept:
    return _BY_KEY[key]


def find_concepts(text: str | None) -> dict[str, str]:
    """Metindeki kavramlar: {kavram_anahtarı: metinde eşleşen ifade}."""
    norm = normalize_text(text)
    if not norm:
        return {}
    found: dict[str, str] = {}
    for c, rx in _compiled():
        m = rx.search(norm)
        if m:
            found[c.key] = m.group(0)
    return found


def concepts_of_terms(terms: list[str]) -> dict[str, list[str]]:
    """Profil terimlerini (beceri, ilgi alanı...) kavramlara eşler: {kavram: [terimler]}."""
    out: dict[str, list[str]] = {}
    for term in terms:
        for key in find_concepts(term):
            out.setdefault(key, []).append(term)
    return out


# --------------------------------------------------------------------------- #
# Bölüm adı → ilgili alan kavramları
# --------------------------------------------------------------------------- #
# Bölüm adları ("Bilgisayar Mühendisliği", "Tıp", "İşletme") ilan metinlerindeki kavram kalıplarına
# genellikle uymaz. Bu tablo bölüm adındaki anahtar kelimeleri, o bölümün doğrudan ilgili sayılacağı
# alanlara eşler. Kalıplar normalleştirilmiş metinde kelime başından aranır.
DEPARTMENT_FIELDS: tuple[tuple[tuple[str, ...], frozenset[str]], ...] = tuple(
    (pats, frozenset(keys)) for pats, keys in (
        (("bilgisayar", "computer"), {"software", "ai", "data", "database", "web", "mobile", "cyber", "cloud"}),
        (("yazilim", "software"), {"software", "web", "mobile", "database", "cloud"}),
        (("yapay zeka", "makine ogren", "artificial intelligence", "machine learning"), {"ai", "ml", "data"}),
        (("veri bilim", "data science", "istatistik", "statistic"), {"data", "ml"}),
        (("yonetim bilisim", "bilisim sistem", "management information"), {"software", "data", "database"}),
        (("bilisim guvenlig", "siber", "cyber"), {"cyber"}),
        (("elektrik", "elektronik", "electrical", "electronic"), {"iot", "chip", "energy", "robotics"}),
        (("mekatronik", "mechatronic", "kontrol ve otomasyon", "otomasyon"), {"robotics", "iot"}),
        (("makine muhendis", "mechanical"), {"robotics", "energy", "defense", "mobility"}),
        (("uzay", "havacilik", "ucak", "aerospace", "aeronautic", "astronot"), {"space", "defense"}),
        (("endustri", "industrial"), {"mobility", "data"}),
        (("enerji", "energy"), {"energy", "sustain"}),
        (("cevre", "environment"), {"sustain", "energy"}),
        (("insaat", "civil engineering", "mimar", "architect", "sehir ve bolge", "urban"), {"smartcity", "sustain"}),
        (("ziraat", "tarim", "agricult", "gida", "food", "biyosistem"), {"agri"}),
        (("tip!", "tip fakultesi", "medicine", "hemsire", "nursing", "eczaci", "pharma", "saglik", "health",
          "biyomedikal", "biomedical", "dis hekim", "dentist", "fizyoterapi", "beslenme"), {"health"}),
        (("biyoloji", "biology", "genetik", "genetic", "molekuler", "molecular", "biyokimya"), {"health"}),
        (("fizik", "physics"), {"quantum"}),
        (("matematik", "mathemat"), {"data"}),
        (("isletme", "business", "iktisat", "ekonomi", "economic", "finans", "finance", "bankacilik", "muhasebe",
          "girisimcilik"), {"fintech", "entre"}),
        (("ogretmen", "egitim", "education", "pedagoji"), {"education"}),
        (("oyun", "game", "grafik tasarim", "dijital tasarim", "animasyon", "animation"), {"games", "arvr"}),
        (("lojistik", "logistic", "ulastirma", "denizcilik", "maritime"), {"mobility"}),
        (("psikoloji", "psychology", "sosyoloji", "sociology", "sosyal hizmet", "hukuk", "law", "uluslararasi iliski",
          "siyaset", "political"), {"social"}),
    )
)


@lru_cache(maxsize=1)
def _department_compiled() -> tuple[tuple[re.Pattern, frozenset[str]], ...]:
    out = []
    for pats, keys in DEPARTMENT_FIELDS:
        alts = "|".join(re.escape(p[:-1]) + r"(?![a-z0-9])" if p.endswith("!") else re.escape(p) for p in pats)
        out.append((re.compile(rf"(?<![a-z0-9])(?:{alts})"), keys))
    return tuple(out)


def department_concepts(department: str | None) -> set[str]:
    """Bölüm adının ilgili olduğu alan kavramları (bölüm adındaki teknik terimler dahil)."""
    norm = normalize_text(department)
    if not norm:
        return set()
    keys = set(find_concepts(department))
    for rx, fields in _department_compiled():
        if rx.search(norm):
            keys |= fields
    return keys
