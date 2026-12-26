"""Turns database rows into API responses and supervisor statistics."""
import json
from collections import Counter, defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from .pipeline.text_analysis import EMOTIONS

SIGNIFICANT = 40  # intensity from which an emotion counts for filters and statistics


def local_day(iso: str, tz: str) -> str:
    return datetime.fromisoformat(iso).astimezone(ZoneInfo(tz)).date().isoformat()


def alerts(report: dict) -> list[str]:
    found = []
    if any(e["label"] in ("anger", "frustration") and e["intensity"] >= 70 for e in report["customer_emotions"]):
        found.append("strong_negative")
    if report["manager_requested"]:
        found.append("manager_requested")
    if report["outcome"] != "resolved" and report["overall_sentiment"] == "negative":
        found.append("unresolved_negative")
    return found


def summary(row) -> dict:
    out = {
        "id": row["id"], "filename": row["filename"], "size": row["size"], "duration": row["duration"],
        "status": row["status"], "stage": row["stage"], "errorCode": row["error_code"],
        "errorDetail": row["error_detail"], "createdAt": row["created_at"], "analyzedAt": row["analyzed_at"],
        "ownerId": row["owner_id"], "agent": row["agent_name"], "coachingFlag": bool(row["coaching_flag"]),
    }
    if row["result"] and row["status"] == "completed":
        result = json.loads(row["result"])
        report = result["report"]
        out.update(
            sentiment=report["overall_sentiment"], outcome=report["outcome"], intent=report["intent"],
            score=result["metrics"]["qa_score"], satisfaction=report["satisfaction"],
            emotions=[{"label": e["label"], "intensity": e["intensity"]} for e in report["customer_emotions"]],
            complaints=report["complaints"], keywords=report["keywords"], alerts=alerts(report),
        )
    return out


def matches(item: dict, tz: str, date_from="", date_to="", employee=None, emotion="") -> bool:
    day = local_day(item["createdAt"], tz)
    if (date_from and day < date_from) or (date_to and day > date_to):
        return False
    if employee and item["ownerId"] != employee:
        return False
    if emotion and not any(e["label"] == emotion and e["intensity"] >= SIGNIFICANT for e in item.get("emotions", [])):
        return False
    return True


def _mean(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values)) if values else None


def stats(items: list[dict], tz: str) -> dict:
    done = [i for i in items if "sentiment" in i]
    days, agents = defaultdict(list), defaultdict(list)
    for item in done:
        days[local_day(item["createdAt"], tz)].append(item)
        agents[item["ownerId"]].append(item)
    emotion_values = defaultdict(list)
    categories, examples = Counter(), {}
    topics = Counter()
    topic_names = {}
    for item in done:
        for e in item["emotions"]:
            if e["intensity"] >= SIGNIFICANT:
                emotion_values[e["label"]].append(e["intensity"])
        for category in {c["category"] for c in item["complaints"]}:
            categories[category] += 1
        for complaint in item["complaints"]:
            examples.setdefault(complaint["category"], {**complaint["text"], "callId": item["id"]})
        for word in item["keywords"]:
            key = word["en"].lower()
            topics[key] += 1
            topic_names[key] = word
    return {
        "totalUploaded": len(items),
        "totalAnalyzed": len(done),
        "satisfaction": _mean(i["satisfaction"] for i in done),
        "avgQa": _mean(i["score"] for i in done),
        "alertCount": sum(1 for i in done if i["alerts"]),
        "sentiment": {k: sum(1 for i in done if i["sentiment"] == k) for k in ("positive", "neutral", "negative")},
        "trend": [{"date": d, "satisfaction": _mean(i["satisfaction"] for i in v), "qa": _mean(i["score"] for i in v),
                   "calls": len(v), "negative": sum(1 for i in v if i["sentiment"] == "negative")}
                  for d, v in sorted(days.items())],
        "emotions": [{"label": l, "calls": len(emotion_values[l]), "avgIntensity": _mean(emotion_values[l])}
                     for l in sorted(EMOTIONS, key=lambda l: -len(emotion_values[l])) if emotion_values[l]],
        "complaints": [{"category": c, "count": n, "example": examples[c]} for c, n in categories.most_common()],
        "topics": [topic_names[k] for k, _ in topics.most_common(8)],
        "agents": sorted(
            ({"id": key, "name": v[0]["agent"], "calls": len(v), "avgQa": _mean(i["score"] for i in v),
              "satisfaction": _mean(i["satisfaction"] for i in v),
              "negative": sum(1 for i in v if i["sentiment"] == "negative"),
              "alerts": sum(1 for i in v if i["alerts"])} for key, v in agents.items()),
            key=lambda a: -(a["avgQa"] if a["avgQa"] is not None else -1)),
        "alerts": [{"callId": i["id"], "agent": i["agent"], "createdAt": i["createdAt"], "kinds": i["alerts"]}
                   for i in done if i["alerts"]][:20],
    }
