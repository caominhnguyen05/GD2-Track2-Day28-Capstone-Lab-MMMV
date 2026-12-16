"""Host-side helpers shared by startup and verification."""
import hashlib
import json
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from generate import DATA, TABLES
from init_env import ENV, values


def compose(*args, stdin=None, capture=False):
    result = subprocess.run(["docker", "compose", *args], text=True, encoding="utf-8", input=stdin,
                            stdout=subprocess.PIPE if capture else None,
                            stderr=subprocess.PIPE if capture else None)
    if result.returncode:
        raise RuntimeError(f"docker compose {args[0]} failed ({result.returncode}). Check local service logs.")
    return result.stdout.strip() if capture else None


def sql(query, db="capstone"):
    return compose("exec", "-T", "postgres", "psql", "-X", "-U", "postgres", "-d", db,
                   "-v", "ON_ERROR_STOP=1", "-qAt", stdin=query, capture=True)


def manifest():
    return json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))


def data_checksum(meta):
    # Only the CSV files are loaded into Postgres. Documents and line endings must not count as a seed change.
    return hashlib.sha256("".join(f"{t}.csv:{meta['sha256'][t + '.csv']}\n" for t in TABLES).encode()).hexdigest()


def legacy_checksums(meta, data=None):
    # Older volumes stored the SHA256 of the whole manifest.json. Before commit 69eb5f1, generate.py wrote
    # documents.json and manifest.json with the platform newline, so on Windows both had CRLF.
    # Read DATA at call time: a default argument would bind the real .work/data at import, so the unit test
    # (which patches DATA) passed only when the host data happened to be seed 28.
    data = DATA if data is None else data
    lf = hashlib.sha256((data / "manifest.json").read_bytes()).hexdigest()
    docs = (data / "documents.json").read_text(encoding="utf-8").replace("\n", "\r\n")
    crlf_meta = dict(meta, sha256=dict(meta["sha256"], **{"documents.json": hashlib.sha256(docs.encode()).hexdigest()}))
    crlf = hashlib.sha256((json.dumps(crlf_meta, indent=2) + "\n").replace("\n", "\r\n").encode()).hexdigest()
    return {lf, crlf}


def seed():
    meta = manifest()
    checksum = data_checksum(meta)
    current = sql("SELECT seed, checksum FROM public.seed_info;")
    if current:
        loaded_seed, loaded = current.split("|")
        if loaded_seed != str(meta["seed"]):
            raise RuntimeError("Seed changed. Use an empty lab volume or restore the original SEED.")
        if loaded != checksum:
            if loaded not in legacy_checksums(meta):
                raise RuntimeError("Seed data changed. Use an empty lab volume or restore the original SEED.")
            sql(f"UPDATE public.seed_info SET checksum='{checksum}' WHERE checksum='{loaded}';")
            print("Seed checksum upgraded to the CSV-only format.")
        print("Seed already loaded. Preserving CRM/ERP changes.")
        return
    statements = ["BEGIN;"]
    for table in TABLES:
        path = DATA / f"{table}.csv"
        if hashlib.sha256(path.read_bytes()).hexdigest() != meta["sha256"][path.name]:
            raise RuntimeError(f"Invalid input: {path.name}")
        statements.extend([f"COPY {table} FROM STDIN WITH (FORMAT csv);", path.read_text(encoding="utf-8").rstrip("\n"), r"\."])
    statements.extend([f"INSERT INTO public.seed_info(seed, checksum) VALUES ({int(meta['seed'])}, '{checksum}');", "COMMIT;"])
    sql("\n".join(statements))
    print("Seed loaded:", meta["seed"], meta["rows"][:3])


def http(port, path, key=None, payload=None, headers=None, allowed=(200,), raw=False):
    headers = dict(headers or {})
    if key:
        headers["Authorization"] = "Bearer " + key
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = Request(f"http://127.0.0.1:{port}{path}", headers=headers,
                  data=json.dumps(payload).encode() if payload is not None else None)
    try:
        response = urlopen(req, timeout=75)
    except HTTPError as err:
        response = err
    with response:
        if response.status not in allowed:
            raise RuntimeError(f"{path} HTTP {response.status}")
        content = response.read().decode()
        return response.status, content if raw or response.status >= 400 else json.loads(content)


KEYS = {
    "AGENT_LLM_KEY": ("agent-api", ["llm"], 1.0),
    "RESEARCH_LLM_KEY": ("research-agent", ["llm"], 0.5),
    "PIPELINE_EMBED_KEY": ("pipeline", ["embed"], 0.25),
    "KNOWLEDGE_EMBED_KEY": ("mcp-knowledge", ["embed"], 0.25),
    # LiteLLM v1.111 bắt xác thực /metrics/ và từ chối virtual key thường. Prometheus dùng khóa riêng
    # chỉ mở route /metrics, ngân sách 0: không gọi được mô hình, không quản trị được proxy.
    "METRICS_SCRAPE_KEY": ("prometheus", ["embed"], 0.0, ["/metrics"]),
}


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def virtual_keys(create=False):
    env = values(ENV)
    for name, (service, models, limit, *routes) in KEYS.items():
        query = f"""SELECT max_budget FROM "LiteLLM_VerificationToken"
                    WHERE token='{token_hash(env[name])}' AND key_alias='{service}';"""
        found = sql(query, "litellm")
        if not found and create:
            http(28108, "/key/generate", env["LITELLM_MASTER_KEY"],
                 dict(key=env[name], key_alias=service, models=models, max_budget=limit,
                      **({"allowed_routes": routes[0]} if routes else {})),
                 allowed=(200, 201))
            found = sql(query, "litellm")
        if not found or float(found) != limit:
            raise RuntimeError(f"Virtual key or budget missing: {service}")
        print(f"{service}: {routes[0][0] if routes else models[0]}, budget USD {limit:.2f}")
