# -*- coding: utf-8 -*-
"""
icain_utils.py: shared library for the ICAIN Vietnamese IT Skill Extraction pipeline.

Vendored from the ICAIN 2026 benchmark code and used unchanged by this pipeline. Contains:
  - config / paths
  - IO helpers (json / jsonl)
  - text builder + list parsing
  - 6-category seed taxonomy + normalization map builder
  - gazetteer matcher (exact + alias, with short-token guard)
  - silver alignment (technical_skills field -> char spans)
  - word-based BIO encoding/decoding (robust for slow tokenizers such as PhoBERT)
  - entity-level evaluation (exact / normalized / per-category / seen-unseen)
  - zero-shot LLM prompt builder + output parser
  - Label Studio integration (config, import tasks, export converter)

Core functions need only the Python standard library.
"""

import os
import re
import ast
import json
from collections import Counter

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
_PROJECT_DIR = os.environ.get("ICAIN_PROJECT_DIR", "/content/drive/MyDrive/ICAIN")

CFG = {
    "PROJECT_DIR": _PROJECT_DIR,
    "DATA_DIR": os.path.join(_PROJECT_DIR, "artifacts"),
    "HF_DATASET": "dinhieufam/VietJobs",
    "IT_CATEGORY": "công_nghệ_thông_tin_kỹ_thuật_số",  # category value in the VietJobs dataset (data, kept as is)
    "TEXT_FIELDS": ["description", "requirements_text"],
    "CATEGORIES": [
        "programming_language",
        "framework_library",
        "database",
        "cloud_devops",
        "tool_platform",
        "ai_data_technology",
    ],
    "SEEDS": [13, 42, 123],
    "PHOBERT_MODEL": "vinai/phobert-base-v2",
    "XLMR_MODEL": "xlm-roberta-base",
    "LLM_MODEL": "Qwen/Qwen3-8B",
    "MAX_LEN": 256,
    "GOLD_SIZE": 300,
    "REANNOTATE_SUBSET": 80,
    "SPLIT": {"train": 0.75, "val": 0.10, "test": 0.15},  # 75/10/15 -> ~1429/190/287 (split ratios of the ICAIN benchmark)
    "SPLIT_SEED": 42,
}


def artifact(*parts):
    os.makedirs(CFG["DATA_DIR"], exist_ok=True)
    return os.path.join(CFG["DATA_DIR"], *parts)


def ensure_dirs():
    os.makedirs(CFG["DATA_DIR"], exist_ok=True)
    for sub in ["predictions", "results", "models", "gold"]:
        os.makedirs(os.path.join(CFG["DATA_DIR"], sub), exist_ok=True)


# --------------------------------------------------------------------------- #
# Train/Val/Test split: stratified (multi-label, posting-level) + LOCK to file
# --------------------------------------------------------------------------- #
def split_assignment_path():
    return os.path.join(CFG["DATA_DIR"], "split_assignment.json")


def load_split():
    """Return {id: 'train'/'val'/'test'} if the split is LOCKED (the file exists), else None."""
    p = split_assignment_path()
    return load_json(p) if os.path.exists(p) else None


def save_split(assignment):
    save_json(assignment, split_assignment_path())


def iterative_stratified_split(docs, ratios=None, seed=42, categories=None):
    """
    Multi-label split at POSTING LEVEL (Sechidis 2011): the rarest label is handled first to balance
    the splits. Returns {id: split}. Each posting belongs to exactly one split (no leakage).
    """
    import random
    from collections import Counter
    ratios = ratios or CFG["SPLIT"]
    cats = categories or CFG["CATEGORIES"]
    rng = random.Random(seed)
    labels = {d["id"]: set(e.get("category") for e in d.get("entities", []) if e.get("category") in cats)
              for d in docs}
    names = list(ratios.keys())
    n = len(docs)
    D = {s: ratios[s] * n for s in names}
    ltot = Counter(l for ls in labels.values() for l in ls)
    C = {l: {s: ratios[s] * ltot[l] for s in names} for l in ltot}
    assigned = {}
    remaining = set(labels)
    while remaining:
        rem = Counter(l for did in remaining for l in labels[did])
        if not rem:
            break
        l = min(rem, key=lambda x: rem[x])
        exs = [did for did in remaining if l in labels[did]]
        rng.shuffle(exs)
        for did in exs:
            best = max(names, key=lambda s: (C[l][s], D[s], rng.random()))
            assigned[did] = best
            remaining.discard(did)
            D[best] -= 1
            for ll in labels[did]:
                C[ll][best] -= 1
    for did in list(remaining):
        best = max(names, key=lambda s: (D[s], rng.random()))
        assigned[did] = best
        D[best] -= 1
    return assigned


def get_splits(docs):
    """
    Get the split. If it is LOCKED (split_assignment.json exists), read it from the file (immutable).
    Otherwise compute the stratified split and SAVE the lock. Returns {id: split}.
    """
    a = load_split()
    if a is None:
        a = iterative_stratified_split(docs, CFG["SPLIT"], CFG["SPLIT_SEED"])
        save_split(a)
    return a


# --------------------------------------------------------------------------- #
# IO helpers
# --------------------------------------------------------------------------- #
def save_json(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_jsonl(rows, path):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def load_jsonl(path):
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


# --------------------------------------------------------------------------- #
# Text helpers
# --------------------------------------------------------------------------- #
def parse_list(x):
    """Convert a stringified list "['A','B']" into a real list; empty/NaN -> []."""
    if isinstance(x, list):
        return x
    if not isinstance(x, str) or not x.strip():
        return []
    try:
        val = ast.literal_eval(x)
        return val if isinstance(val, list) else []
    except (ValueError, SyntaxError):
        return []


def build_text(row):
    """Concatenate the two model-input fields with a newline separator."""
    parts = []
    for fld in CFG["TEXT_FIELDS"]:
        v = row.get(fld, "")
        if isinstance(v, float):
            v = ""
        parts.append(str(v) if v is not None else "")
    return "\n".join(parts).strip()


# --------------------------------------------------------------------------- #
# Seed taxonomy + normalization (canonical -> list of surface aliases)
# --------------------------------------------------------------------------- #
# Aliases include Vietnamese terms on purpose: they are matched against Vietnamese posting text.
DEFAULT_TAXONOMY = {
    "programming_language": {
        "Python": ["python"],
        "Java": ["java"],
        "JavaScript": ["javascript", "js", "java script", "ecmascript"],
        "TypeScript": ["typescript", "ts"],
        "C#": ["c#", "c sharp", "csharp", "c-sharp"],
        "C++": ["c++", "cpp", "cplusplus"],
        "C": ["c language", "ngôn ngữ c", "lập trình c"],
        "PHP": ["php"],
        "Go": ["golang", "ngôn ngữ go"],
        "Ruby": ["ruby"],
        "Kotlin": ["kotlin"],
        "Swift": ["swift"],
        "SQL": ["sql"],
        "PL/SQL": ["pl/sql", "plsql"],
        "T-SQL": ["t-sql", "tsql"],
        "R": ["ngôn ngữ r"],
        "Scala": ["scala"],
        "Rust": ["rust"],
        "Dart": ["dart"],
        "Objective-C": ["objective-c", "objective c", "objc"],
        "Perl": ["perl"],
        "MATLAB": ["matlab"],
        "Groovy": ["groovy"],
        "Shell": ["shell script", "shell scripting", "bash", "shell"],
        "PowerShell": ["powershell"],
        "VB.NET": ["vb.net", "visual basic .net", "vbnet"],
        "VBA": ["vba", "visual basic for applications"],
        "Assembly": ["assembly", "asm"],
        "Solidity": ["solidity"],
        "Elixir": ["elixir"],
        "Haskell": ["haskell"],
        "Lua": ["lua"],
        "ABAP": ["abap"],
        "COBOL": ["cobol"],
        "F#": ["f#", "fsharp"],
    },
    "framework_library": {
        "React": ["react", "reactjs", "react.js", "react js"],
        "Angular": ["angular", "angularjs", "angular.js"],
        "Vue.js": ["vue", "vuejs", "vue.js"],
        "Node.js": ["node.js", "nodejs", "node js"],
        "Next.js": ["next.js", "nextjs"],
        "Nuxt.js": ["nuxt", "nuxtjs", "nuxt.js"],
        "Svelte": ["svelte", "sveltekit"],
        "Spring Boot": ["spring boot", "springboot"],
        "Spring": ["spring framework", "spring mvc", "spring"],
        ".NET": [".net", "dotnet"],
        ".NET Core": [".net core", "dotnet core", ".net 5", ".net 6", ".net 7", ".net 8"],
        "ASP.NET": ["asp.net", "asp .net", "aspnet", "asp.net core", "asp.net mvc"],
        "Entity Framework": ["entity framework", "ef core"],
        "Django": ["django"],
        "Flask": ["flask"],
        "FastAPI": ["fastapi"],
        "Laravel": ["laravel"],
        "Symfony": ["symfony"],
        "CodeIgniter": ["codeigniter"],
        "Ruby on Rails": ["ruby on rails", "rails", "ror"],
        "Express.js": ["express", "expressjs", "express.js"],
        "NestJS": ["nestjs", "nest.js"],
        "TensorFlow": ["tensorflow", "tf"],
        "PyTorch": ["pytorch", "torch"],
        "Keras": ["keras"],
        "jQuery": ["jquery"],
        "Bootstrap": ["bootstrap"],
        "Tailwind CSS": ["tailwind", "tailwindcss", "tailwind css"],
        "RESTful API": ["restful api", "rest api", "restful", "rest"],
        "gRPC": ["grpc"],
        "GraphQL": ["graphql"],
        "Flutter": ["flutter"],
        "React Native": ["react native"],
        "Xamarin": ["xamarin"],
        "Ionic": ["ionic"],
        "Redux": ["redux"],
        "RxJS": ["rxjs"],
        "Pandas": ["pandas"],
        "NumPy": ["numpy"],
        "Scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
        "Hibernate": ["hibernate"],
        "Kotlin Coroutines": ["coroutines"],
        "Vuex": ["vuex"],
        "Webpack": ["webpack"],
        "Vite": ["vite"],
        "jUnit": ["junit"],
        "Cypress": ["cypress"],
        "Jest": ["jest"],
    },
    "database": {
        "MySQL": ["mysql"],
        "PostgreSQL": ["postgresql", "postgres", "postgre sql"],
        "MongoDB": ["mongodb", "mongo"],
        "Oracle": ["oracle", "oracle db", "oracle database"],
        "SQL Server": ["sql server", "mssql", "microsoft sql server", "ms sql"],
        "Redis": ["redis"],
        "SQLite": ["sqlite"],
        "Elasticsearch": ["elasticsearch", "elastic search", "elk"],
        "Cassandra": ["cassandra", "apache cassandra"],
        "MariaDB": ["mariadb"],
        "Firebase": ["firebase", "firestore"],
        "DynamoDB": ["dynamodb", "dynamo db"],
        "Neo4j": ["neo4j"],
        "CouchDB": ["couchdb"],
        "Couchbase": ["couchbase"],
        "InfluxDB": ["influxdb"],
        "Snowflake": ["snowflake"],
        "BigQuery": ["bigquery", "big query"],
        "Redshift": ["redshift", "amazon redshift"],
        "DB2": ["db2", "ibm db2"],
        "Microsoft Access": ["microsoft access", "ms access"],
        "MSSQL": ["mssql"],
        "NoSQL": ["nosql"],
    },
    "cloud_devops": {
        "AWS": ["aws", "amazon web services"],
        "Azure": ["azure", "microsoft azure"],
        "GCP": ["gcp", "google cloud", "google cloud platform"],
        "Docker": ["docker"],
        "Kubernetes": ["kubernetes", "k8s"],
        "CI/CD": ["ci/cd", "cicd", "ci cd"],
        "Jenkins": ["jenkins"],
        "GitLab CI": ["gitlab ci", "gitlab-ci"],
        "GitHub Actions": ["github actions"],
        "CircleCI": ["circleci", "circle ci"],
        "Linux": ["linux", "ubuntu", "centos", "debian", "redhat", "red hat"],
        "Unix": ["unix"],
        "Windows Server": ["windows server"],
        "Git": ["git"],
        "GitLab": ["gitlab"],
        "GitHub": ["github"],
        "Bitbucket": ["bitbucket"],
        "SVN": ["svn", "subversion"],
        "Jira": ["jira"],
        "Confluence": ["confluence"],
        "Kafka": ["kafka", "apache kafka"],
        "RabbitMQ": ["rabbitmq"],
        "ActiveMQ": ["activemq"],
        "Terraform": ["terraform"],
        "Ansible": ["ansible"],
        "Puppet": ["puppet"],
        "Chef": ["chef"],
        "Nginx": ["nginx"],
        "Apache": ["apache http", "apache httpd", "apache server"],
        "Prometheus": ["prometheus"],
        "Grafana": ["grafana"],
        "Helm": ["helm"],
        "OpenShift": ["openshift"],
        "Vagrant": ["vagrant"],
        "ELK Stack": ["elk stack", "logstash", "kibana"],
        "Microservices": ["microservices", "microservice", "vi dịch vụ"],
        "Serverless": ["serverless", "lambda", "aws lambda"],
        "Load Balancing": ["load balancing", "load balancer"],
    },
    "tool_platform": {
        "Photoshop": ["photoshop", "adobe photoshop", "pts"],
        "Illustrator": ["illustrator", "adobe illustrator"],
        "Figma": ["figma"],
        "Sketch": ["sketch"],
        "Adobe XD": ["adobe xd", "xd"],
        "InDesign": ["indesign", "adobe indesign"],
        "Premiere": ["premiere", "premiere pro", "adobe premiere"],
        "After Effects": ["after effects", "after effect", "ae"],
        "CorelDRAW": ["coreldraw", "corel draw", "corel"],
        "AutoCAD": ["autocad", "auto cad"],
        "3ds Max": ["3ds max", "3dsmax"],
        "Blender": ["blender"],
        # Excel is excluded from the taxonomy: it is treated as office software, not an IT skill (decision of the ICAIN benchmark).
        "Power BI": ["power bi", "powerbi"],
        "Tableau": ["tableau"],
        "Google Analytics": ["google analytics", "ga4"],
        "Postman": ["postman"],
        "Selenium": ["selenium"],
        "SoapUI": ["soapui", "soap ui"],
        "JMeter": ["jmeter", "apache jmeter"],
        "Visual Studio": ["visual studio", "vs2019", "vs2022"],
        "VS Code": ["vscode", "vs code", "visual studio code"],
        "IntelliJ IDEA": ["intellij", "intellij idea"],
        "Eclipse": ["eclipse"],
        "Android Studio": ["android studio"],
        "Xcode": ["xcode"],
        "SAP": ["sap"],
        "Salesforce": ["salesforce"],
        "WordPress": ["wordpress"],
        "Magento": ["magento"],
        "Shopify": ["shopify"],
        "Odoo": ["odoo"],
        "UML": ["uml", "unified modeling language"],
        "BPMN": ["bpmn", "business process model and notation", "business process modeling notation"],
    },
    "ai_data_technology": {
        "Machine Learning": ["machine learning", "học máy", "ml"],
        "Deep Learning": ["deep learning", "học sâu", "mạng nơ-ron", "neural network", "neural networks"],
        "NLP": ["nlp", "natural language processing", "xử lý ngôn ngữ tự nhiên"],
        "Computer Vision": ["computer vision", "thị giác máy tính", "cv"],
        "Generative AI": ["generative ai", "gen ai", "genai"],
        "LLM": ["llm", "large language model", "large language models"],
        "Data Engineering": ["data engineering", "kỹ thuật dữ liệu"],
        "Data Analysis": ["data analysis", "phân tích dữ liệu", "data analytics"],
        "Data Science": ["data science", "khoa học dữ liệu"],
        "Data Pipeline": ["data pipeline"],
        "Data Warehouse": ["data warehouse", "dwh"],
        "Data Mining": ["data mining", "khai phá dữ liệu"],
        "Big Data": ["big data", "dữ liệu lớn"],
        "Hadoop": ["hadoop"],
        "Spark": ["spark", "apache spark", "pyspark"],
        "Airflow": ["airflow", "apache airflow"],
        "Kafka Streams": ["kafka streams"],
        "ETL": ["etl"],
        "OpenCV": ["opencv"],
        "Reinforcement Learning": ["reinforcement learning", "học tăng cường"],
        "Recommendation System": ["recommendation system", "recommender system", "hệ gợi ý"],
        "Statistics": ["statistics", "thống kê"],
        "MLOps": ["mlops"],
        "Hugging Face": ["hugging face", "huggingface", "transformers"],
        "LangChain": ["langchain"],
    },
}

# Short / ambiguous surfaces that need a STRONG context guard to be accepted.
SHORT_AMBIGUOUS = {"c", "r", "go", "ai", "js", "ts", "ml", "ae", "pts"}
# Only strong, specific cues license a short/ambiguous surface. Generic words
# (Vietnamese "experience", "use", ...) are intentionally excluded: they appear in almost
# every posting and would turn "C"/"R" into massive false positives.
# Vietnamese cues are kept on purpose: they are matched against Vietnamese posting text.
STRONG_CUES = [
    "lập trình", "ngôn ngữ", "programming language", "programming", "language",
    "code bằng", "viết bằng", "coding", "develop in",
]
CONTEXT_CUES = STRONG_CUES  # backward-compat alias


def build_normalization_map(taxonomy=None):
    """Return (alias_lower -> canonical), (canonical -> category)."""
    taxonomy = taxonomy or DEFAULT_TAXONOMY
    alias2canon = {}
    canon2cat = {}
    for cat, skills in taxonomy.items():
        for canon, aliases in skills.items():
            canon2cat[canon] = cat
            alias2canon[canon.lower()] = canon
            for a in aliases:
                alias2canon[a.lower()] = canon
    return alias2canon, canon2cat


def build_gazetteer(taxonomy=None):
    """
    Build matcher entries sorted by surface length (desc) so longer (multi-word)
    skills win over shorter ones. Each entry:
        {"surface", "canonical", "category", "regex", "is_short"}
    """
    taxonomy = taxonomy or DEFAULT_TAXONOMY
    entries = []
    seen = set()
    for cat, skills in taxonomy.items():
        for canon, aliases in skills.items():
            for s in [canon] + list(aliases):
                key = s.lower()
                if key in seen:
                    continue
                seen.add(key)
                rx = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(s) + r"(?![A-Za-z0-9_])",
                                re.IGNORECASE)
                entries.append({"surface": s, "canonical": canon, "category": cat,
                                "regex": rx, "is_short": key in SHORT_AMBIGUOUS or len(key) <= 2})
    entries.sort(key=lambda e: len(e["surface"]), reverse=True)
    return entries


def _context_ok(text, start, end, window=22):
    """Accept a short/ambiguous surface only if a strong programming cue is close by."""
    left = text[max(0, start - window):start].lower()
    right = text[end:end + window].lower()
    ctx = left + " " + right
    return any(cue in ctx for cue in STRONG_CUES)


def gazetteer_match(text, gaz, use_short_guard=True):
    """Return non-overlapping entities from a gazetteer over `text`."""
    if not text:
        return []
    occupied = [False] * len(text)
    ents = []
    for e in gaz:
        for m in e["regex"].finditer(text):
            s, t = m.start(), m.end()
            if any(occupied[s:t]):
                continue
            if e["is_short"] and use_short_guard and not _context_ok(text, s, t):
                continue
            ents.append({"start": s, "end": t, "text": text[s:t],
                         "canonical": e["canonical"], "category": e["category"]})
            for i in range(s, t):
                occupied[i] = True
    ents.sort(key=lambda x: x["start"])
    return ents


# --------------------------------------------------------------------------- #
# Silver alignment: map the dataset's technical_skills strings onto char spans
# --------------------------------------------------------------------------- #
def align_silver(text, skill_list, alias2canon, canon2cat):
    """
    For each silver skill string, find verbatim (case-insensitive, boundary-guarded)
    occurrences in text. Returns (entities, matched_count, total_count).
    """
    if not text:
        return [], 0, len(skill_list or [])
    occupied = [False] * len(text)
    ents, matched, total = [], 0, 0
    skills_sorted = sorted({s.strip() for s in (skill_list or []) if s and s.strip()},
                           key=len, reverse=True)
    for s in skills_sorted:
        total += 1
        rx = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(s) + r"(?![A-Za-z0-9_])", re.IGNORECASE)
        found_any = False
        for m in rx.finditer(text):
            a, b = m.start(), m.end()
            if any(occupied[a:b]):
                found_any = True
                continue
            canon = alias2canon.get(s.lower(), s)
            cat = canon2cat.get(canon, "UNK")
            ents.append({"start": a, "end": b, "text": text[a:b],
                         "canonical": canon, "category": cat})
            for i in range(a, b):
                occupied[i] = True
            found_any = True
        if found_any:
            matched += 1
    ents.sort(key=lambda x: x["start"])
    return ents, matched, total


# --------------------------------------------------------------------------- #
# BIO labels
# --------------------------------------------------------------------------- #
# Per-category BIO: PhoBERT/XLM-R predict the skill CATEGORY directly, which supports per-category
# analysis. Labels = O + B-/I-<category> for 6 categories = 13 labels.
LABEL_LIST = ["O"] + ["%s-%s" % (p, c) for c in CFG["CATEGORIES"] for p in ("B", "I")]
LABEL2ID = {l: i for i, l in enumerate(LABEL_LIST)}
ID2LABEL = {i: l for l, i in LABEL2ID.items()}

# Do NOT join on "/" so that "Docker/Kubernetes" and "MySQL/MongoDB" split into separate skills
# (CI/CD and TCP/IP span several tokens but are still labelled correctly with B-/I-). Used only for BIO encoding.
_WORD_RE = re.compile(r"\.?\w+(?:[.+#_-]\w+)*[+#]*|[^\w\s]", re.UNICODE)


def split_words(text):
    """
    Tokens with char offsets: [(word, start, end)]. Keeps skill-friendly chars
    (. + # / _ -) inside a token so Node.js, C++, C#, CI/CD, .NET stay intact,
    but splits off trailing punctuation (commas, periods, parentheses).
    """
    return [(m.group(0), m.start(), m.end()) for m in _WORD_RE.finditer(text or "")]


def words_to_bio(word_spans, entities):
    """BIO per category. Longer entities win when tokens overlap (overlap-protected),
    only entities with a valid category are tagged, entities with offset < 0 are skipped."""
    tags = ["O"] * len(word_spans)
    cats = set(CFG["CATEGORIES"])
    ents = [e for e in entities if e.get("category") in cats
            and e.get("start", -1) is not None and e.get("start", -1) >= 0
            and e.get("end", -1) > e.get("start", -1)]
    ents.sort(key=lambda e: (e["start"], -(e["end"] - e["start"])))
    for e in ents:
        cat = e["category"]
        idx = [i for i, (w, a, b) in enumerate(word_spans)
               if b > e["start"] and a < e["end"] and tags[i] == "O"]
        if not idx:
            continue
        tags[idx[0]] = "B-" + cat
        for i in idx[1:]:
            tags[i] = "I-" + cat
    return tags


def encode_example(text, entities, tokenizer, max_len):
    """
    Tokenize word-by-word (works for slow & fast tokenizers). Only the first
    subword of each word carries the label; the rest get -100.
    """
    wspans = split_words(text)
    wtags = words_to_bio(wspans, entities)
    cls_id, sep_id = tokenizer.cls_token_id, tokenizer.sep_token_id
    unk_id = tokenizer.unk_token_id if tokenizer.unk_token_id is not None else 0
    input_ids = [cls_id] if cls_id is not None else []
    labels = [-100] if cls_id is not None else []
    first_pos = []
    truncated = False
    for (w, a, b), tag in zip(wspans, wtags):
        if truncated:
            first_pos.append(None)
            continue
        sub = tokenizer.convert_tokens_to_ids(tokenizer.tokenize(w))
        if not sub:
            sub = [unk_id]
        if len(input_ids) + len(sub) + 1 > max_len:
            truncated = True
            first_pos.append(None)
            continue
        first_pos.append(len(input_ids))
        input_ids.extend(sub)
        labels.append(LABEL2ID[tag])
        labels.extend([-100] * (len(sub) - 1))
    if sep_id is not None:
        input_ids.append(sep_id)
        labels.append(-100)
    return {"input_ids": input_ids, "attention_mask": [1] * len(input_ids),
            "labels": labels, "word_spans": wspans, "first_pos": first_pos}


def decode_example(word_spans, first_pos, pred_ids, text):
    """Merge word-level predictions (via first-subword positions) into entities."""
    wtags = []
    for j, (w, a, b) in enumerate(word_spans):
        fp = first_pos[j] if j < len(first_pos) else None
        wtags.append("O" if (fp is None or fp >= len(pred_ids)) else ID2LABEL[int(pred_ids[fp])])
    ents, cur = [], None
    for (w, a, b), tag in zip(word_spans, wtags):
        if tag.startswith("B-"):
            if cur:
                ents.append(cur)
            cur = {"start": a, "end": b, "category": tag[2:]}
        elif tag.startswith("I-") and cur is not None:
            cur["end"] = b   # continue the span, keep the category of the first B- tag
        else:
            if cur:
                ents.append(cur)
                cur = None
    if cur:
        ents.append(cur)
    for e in ents:
        e["text"] = text[e["start"]:e["end"]]
    return ents


# --------------------------------------------------------------------------- #
# Evaluation
# --------------------------------------------------------------------------- #
def _norm_key(e):
    return (e.get("canonical") or e.get("text", "")).strip().lower()


def prf(tp, fp, fn):
    p = tp / (tp + fp) if (tp + fp) else 0.0
    r = tp / (tp + fn) if (tp + fn) else 0.0
    f = 2 * p * r / (p + r) if (p + r) else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4),
            "tp": tp, "fp": fp, "fn": fn}


def _score_counter(gold_docs, pred_docs, key_fn):
    tp = fp = fn = 0
    for did in set(gold_docs) | set(pred_docs):
        gk = Counter(k for k in (key_fn(e) for e in gold_docs.get(did, [])) if k is not None)
        pk = Counter(k for k in (key_fn(e) for e in pred_docs.get(did, [])) if k is not None)
        for k, c in pk.items():
            m = min(c, gk.get(k, 0))
            tp += m
            fp += c - m
        for k, c in gk.items():
            fn += c - min(c, pk.get(k, 0))
    return prf(tp, fp, fn)


def evaluate(gold_docs, pred_docs, seen_canon=None):
    """Full metric suite. gold_docs / pred_docs: dict id -> list[entity dicts]."""
    res = {}
    res["exact_span"] = _score_counter(gold_docs, pred_docs, lambda e: (e["start"], e["end"]))
    res["normalized"] = _score_counter(gold_docs, pred_docs, _norm_key)
    res["normalized_cat"] = _score_counter(
        gold_docs, pred_docs, lambda e: (_norm_key(e), e.get("category", "UNK")))
    per_cat = {}
    for cat in CFG["CATEGORIES"] + ["UNK"]:
        g = {d: [e for e in es if e.get("category") == cat] for d, es in gold_docs.items()}
        p = {d: [e for e in es if e.get("category") == cat] for d, es in pred_docs.items()}
        if any(g.values()) or any(p.values()):
            per_cat[cat] = _score_counter(g, p, _norm_key)
    res["per_category"] = per_cat
    cat_f1s = [v["f1"] for k, v in per_cat.items() if k in CFG["CATEGORIES"]]
    res["macro_f1"] = round(sum(cat_f1s) / len(cat_f1s), 4) if cat_f1s else 0.0
    res["micro_f1"] = res["normalized"]["f1"]
    if seen_canon is not None:
        seen_canon = {c.lower() for c in seen_canon}
        for name, keep_seen in [("seen", True), ("unseen", False)]:
            g = {d: [e for e in es if (_norm_key(e) in seen_canon) == keep_seen]
                 for d, es in gold_docs.items()}
            p = {d: [e for e in es if (_norm_key(e) in seen_canon) == keep_seen]
                 for d, es in pred_docs.items()}
            res[name] = _score_counter(g, p, _norm_key)
    return res


def docs_to_id_map(docs, ent_key="entities"):
    return {d["id"]: d.get(ent_key, []) for d in docs}


# --------------------------------------------------------------------------- #
# Zero-shot LLM prompt
# --------------------------------------------------------------------------- #
LLM_SYSTEM_PROMPT = (
    "You are an information extraction system for Vietnamese IT job postings.\n"
    "Identify every mention of a technical IT skill in the given text and\n"
    "return it as structured JSON. Do not explain your reasoning. Do not\n"
    "include any text outside the JSON object.\n\n"
    "Skill categories (use exactly one per entity):\n"
    "- programming_language\n- framework_library\n- database\n"
    "- cloud_devops\n- tool_platform\n- ai_data_technology\n\n"
    "For each skill mention found in the text, extract:\n"
    "- \"span\": the exact substring as it appears in the text (verbatim,\n"
    "  character-for-character, preserving original casing and spelling)\n"
    "- \"start_char\" / \"end_char\": character offsets of the span within the\n"
    "  provided text (0-indexed, end exclusive)\n"
    "- \"category\": one of the six categories above\n"
    "- \"canonical\": the normalized/standard form of the skill (e.g.,\n"
    "  \"ReactJS\", \"React.js\", \"React\" -> \"React\"). If unsure, copy the span.\n\n"
    "Only extract technical IT skills. Do NOT extract soft skills (e.g.,\n"
    "communication, teamwork, leadership), job titles, degrees, years of\n"
    "experience, or company names.\n\n"
    "If no skills are found, return an empty array.\n\n"
    "Output strict JSON only (no markdown fences, no commentary):\n"
    "{\"skills\": [{\"span\": \"...\", \"start_char\": 0, \"end_char\": 0, "
    "\"category\": \"...\", \"canonical\": \"...\"}]}"
)


def llm_user_prompt(text):
    # Exact user prompt of the ICAIN paper, kept in Vietnamese on purpose so that Qwen3-8B results stay comparable.
    q = '"""'
    return "Văn bản (tin tuyển dụng IT, tiếng Việt):\n" + q + "\n" + text + "\n" + q


def parse_llm_json(raw_text):
    """Best-effort parse of the model's JSON output into a skills list."""
    if not raw_text:
        return []
    s = raw_text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*", "", s).strip()
        if s.endswith("```"):
            s = s[:-3].strip()
    a, b = s.find("{"), s.rfind("}")
    if a != -1 and b != -1 and b > a:
        s = s[a:b + 1]
    try:
        obj = json.loads(s)
    except Exception:
        return []
    skills = obj.get("skills", []) if isinstance(obj, dict) else []
    out = []
    for sk in skills:
        if not isinstance(sk, dict):
            continue
        out.append({"text": sk.get("span", ""), "start": sk.get("start_char", -1),
                    "end": sk.get("end_char", -1), "category": sk.get("category", "UNK"),
                    "canonical": sk.get("canonical") or sk.get("span", "")})
    return out


def repair_offsets(text, ents):
    """If LLM offsets are wrong/missing, relocate the span by searching text."""
    for e in ents:
        span = e.get("text", "")
        s, t = e.get("start", -1), e.get("end", -1)
        if span and 0 <= s < t <= len(text) and text[s:t].lower() == span.lower():
            continue
        idx = text.lower().find(span.lower()) if span else -1
        if idx != -1:
            e["start"], e["end"] = idx, idx + len(span)
        else:
            e["start"], e["end"] = -1, -1  # hallucination candidate
    return ents


# --------------------------------------------------------------------------- #
# Label Studio integration
# --------------------------------------------------------------------------- #
def labelstudio_config_xml(categories=None):
    categories = categories or CFG["CATEGORIES"]
    palette = ["#FF6B6B", "#4ECDC4", "#FFD93D", "#6BCB77", "#4D96FF", "#B983FF", "#C0C0C0"]
    labels = "\n".join('    <Label value="%s" background="%s"/>' % (c, palette[i % len(palette)])
                       for i, c in enumerate(categories))
    return ("<View>\n"
            '  <Labels name="label" toName="text">\n'
            + labels + "\n"
            "  </Labels>\n"
            '  <Text name="text" value="$text"/>\n'
            "</View>\n")


def gold_tasks_from_silver(docs, model_version="silver"):
    tasks = []
    for d in docs:
        results = []
        for e in d.get("entities", []):
            cat = e.get("category", "UNK")
            if cat not in CFG["CATEGORIES"]:
                cat = CFG["CATEGORIES"][0]
            results.append({"from_name": "label", "to_name": "text", "type": "labels",
                            "value": {"start": e["start"], "end": e["end"],
                                      "text": e.get("text", ""), "labels": [cat]}})
        tasks.append({"data": {"text": d["text"], "id": d["id"]},
                      "predictions": [{"model_version": model_version, "result": results}]})
    return tasks


def labelstudio_to_gold(ls_export, alias2canon=None, canon2cat=None):
    alias2canon = alias2canon or {}
    canon2cat = canon2cat or {}
    gold = []
    for task in ls_export:
        data = task.get("data", {})
        text = data.get("text", "")
        did = data.get("id") or str(task.get("id", ""))
        anns = task.get("annotations") or task.get("completions") or []
        ents = []
        if anns:
            for r in anns[0].get("result", []):
                v = r.get("value", {})
                if "start" not in v or "end" not in v:
                    continue
                surface = v.get("text") or text[v["start"]:v["end"]]
                cats = v.get("labels", []) or []
                cat = cats[0] if cats else "UNK"
                canon = alias2canon.get(surface.lower(), surface)
                if canon in canon2cat and cat == "UNK":
                    cat = canon2cat[canon]
                ents.append({"start": v["start"], "end": v["end"], "text": surface,
                             "canonical": canon, "category": cat})
        ents.sort(key=lambda x: x["start"])
        gold.append({"id": did, "text": text, "entities": ents})
    return gold


if __name__ == "__main__":
    a2c, c2c = build_normalization_map()
    print("canonical skills:", len(c2c), "| aliases:", len(a2c))
    gaz = build_gazetteer()
    # Vietnamese sample posting sentence (test input)
    txt = "Thành thạo Python, ReactJS và Docker; ưu tiên biết Kubernetes (K8s)."
    ents = gazetteer_match(txt, gaz)
    print("matched:", [(e["text"], e["canonical"], e["category"]) for e in ents])
