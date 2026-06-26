import os
import sys
import json
import base64
import random
from datetime import datetime
import requests
from dotenv import load_dotenv

# Ensure stdout and stderr use UTF-8 on Windows terminal environments
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

# Load environment variables
load_dotenv()

# Topic angles to rotate for fresh content each generation
TOPIC_ANGLES = [
    ("cost-reduction", "Focus on how Kubo reduces operational costs by 70-90% compared to traditional K8s. Use specific cost metrics and ROI arguments."),
    ("yaml-hell", "Focus on the pain of YAML management complexity — debugging thousands of lines, version conflicts, human error. Position Kubo as the escape from YAML hell."),
    ("ai-ready-infra", "Focus on Kubo as the ideal foundation for AI/ML workloads — GPU scheduling, rapid scaling, and ML pipeline integration out of the box."),
    ("speed-to-market", "Focus on deployment speed — from weeks to minutes. Target CTOs who need to ship faster and can't wait for SRE teams."),
    ("security-first", "Focus on Kubo's secure-by-default approach — zero-trust networking, automatic compliance, data sovereignty for Japanese enterprises."),
    ("sre-burnout", "Focus on SRE team burnout and hiring challenges. Position Kubo as the solution that lets generalist engineers manage infrastructure."),
    ("multi-cloud", "Focus on multi-cloud and hybrid-cloud flexibility — run on any provider or on-prem without vendor lock-in."),
    ("enterprise-adoption", "Focus on enterprise success stories and adoption patterns. Use hypothetical case study metrics from manufacturing/finance sectors."),
]

INFOTYPES = [
    ("metrics", "Before vs After comparison card showing traditional K8s pain vs Kubo benefits"),
    ("workflow", "3-step deployment workflow/process flowchart"),
    ("stats", "Key statistics showcase with 3-4 big impactful numbers"),
    ("quote", "Impact quote or testimonial callout card with a bold statement"),
    ("timeline", "Timeline showing milestones or evolution stages"),
]

def _build_user_prompt():
    """Build a unique user prompt with random topic angle, card types, and timestamp."""
    angle_slug, angle_desc = random.choice(TOPIC_ANGLES)
    today = datetime.now().strftime("%Y年%m月%d日")
    
    # Pick 2 random infographic types for this generation
    chosen_types = random.sample(INFOTYPES, 2)
    type_0_name, type_0_desc = chosen_types[0]
    type_1_name, type_1_desc = chosen_types[1]
    
    return (
        f"Generate a completely new and unique marketing newsletter for {today}. "
        f"Topic angle: {angle_desc} "
        f"IMPORTANT: This newsletter must be DIFFERENT from any previous generation. "
        f"Use fresh statistics, new metaphors, different opening hooks, and unique phrasing. "
        f"The email_body_markdown MUST be at least 500 characters long with multiple paragraphs, "
        f"discussing pain points, solutions, and a clear CTA in professional Japanese. "
        f"Generate EXACTLY 2 infographic cards in the images array: "
        f"IMAGE_0 should be type '{type_0_name}' ({type_0_desc}), "
        f"IMAGE_1 should be type '{type_1_name}' ({type_1_desc}). "
        f"Place [IMAGE_0] and [IMAGE_1] naturally in the newsletter body. "
        f"The campaign slug should reflect the angle: '{angle_slug}'."
    )

def generate_newsletter_content():
    ollama_url = os.getenv("OLLAMA_BASE_URL")
    model = os.getenv("OLLAMA_MODEL", "qwen3.5:4b")
    username = os.getenv("OLLAMA_USERNAME")
    password = os.getenv("OLLAMA_PASSWORD")
    
    print(f"Connecting to Ollama at: {ollama_url} (model: {model})")
    
    # Prepare basic auth headers
    auth_str = f"{username}:{password}"
    b64_auth = base64.b64encode(auth_str.encode()).decode()
    headers = {
        "Authorization": f"Basic {b64_auth}",
        "Content-Type": "application/json"
    }
    
    # Define system prompt guiding the generation of both newsletter content and infographic data
    system_prompt = (
        "You are an expert technical marketer and copywriter for B2B SaaS. "
        "Your task is to write a high-converting newsletter and generate structured data for two marketing infographics for 'kubo.hexabase.io'. "
        "Kubo is an 'AI Ready', YAML-free Kubernetes container platform that simplifies cluster provisioning, management, and security. "
        "You must respond ONLY with a valid JSON object matching this schema. "
        "The 'images' array must contain EXACTLY 2 objects. Each object has a 'type' field that determines its structure.\n\n"
        "## AVAILABLE IMAGE TYPES (pick 2 different ones per generation):\n\n"
        "### Type: 'metrics' — Before vs After comparison\n"
        "{\n"
        '  "type": "metrics",\n'
        '  "title": "Card Title in Japanese",\n'
        '  "subtitle": "Card Subtitle",\n'
        '  "metrics": {\n'
        '    "before_label": "従来のK8s構築・運用",\n'
        '    "before_time": "3日〜1週間",\n'
        '    "before_yaml": "数千行 of YAML作成・デバッグ",\n'
        '    "before_cost": "高度な専門SREエンジニアが必要",\n'
        '    "after_label": "Kuboによるコンテナ構築",\n'
        '    "after_time": "15分以下 (ボタン一つ)",\n'
        '    "after_yaml": "0行 (YAML管理不要)",\n'
        '    "after_cost": "直感的なGUI / 運用工数90%削減"\n'
        "  }\n"
        "}\n\n"
        "### Type: 'workflow' — 3-step process flowchart\n"
        "{\n"
        '  "type": "workflow",\n'
        '  "title": "Card Title in Japanese",\n'
        '  "subtitle": "Card Subtitle",\n'
        '  "flowchart_steps": [\n'
        '    {"step": "1", "title": "Step Title", "desc": "Step description"},\n'
        '    {"step": "2", "title": "Step Title", "desc": "Step description"},\n'
        '    {"step": "3", "title": "Step Title", "desc": "Step description"}\n'
        "  ]\n"
        "}\n\n"
        "### Type: 'stats' — Key statistics showcase with big numbers\n"
        "{\n"
        '  "type": "stats",\n'
        '  "title": "Card Title in Japanese",\n'
        '  "subtitle": "Card Subtitle",\n'
        '  "statistics": [\n'
        '    {"value": "90%", "label": "運用工数の削減", "description": "Short context for this stat"},\n'
        '    {"value": "15分", "label": "クラスター構築", "description": "Short context for this stat"},\n'
        '    {"value": "0行", "label": "YAML管理", "description": "Short context for this stat"},\n'
        '    {"value": "3x", "label": "デプロイ速度向上", "description": "Short context for this stat"}\n'
        "  ]\n"
        "}\n\n"
        "### Type: 'quote' — Impact quote or testimonial callout\n"
        "{\n"
        '  "type": "quote",\n'
        '  "title": "Card Title in Japanese",\n'
        '  "subtitle": "Card Subtitle",\n'
        '  "quote_text": "A powerful, bold statement or hypothetical customer quote in Japanese about Kubo\'s impact",\n'
        '  "attribution": "— CTO, 大手製造業",\n'
        '  "highlight_stats": [\n'
        '    {"value": "70%", "label": "コスト削減"},\n'
        '    {"value": "1/10", "label": "構築時間"}\n'
        "  ]\n"
        "}\n\n"
        "### Type: 'timeline' — Timeline of milestones or evolution\n"
        "{\n"
        '  "type": "timeline",\n'
        '  "title": "Card Title in Japanese",\n'
        '  "subtitle": "Card Subtitle",\n'
        '  "milestones": [\n'
        '    {"phase": "Phase 1", "title": "課題認識", "desc": "Description of this phase"},\n'
        '    {"phase": "Phase 2", "title": "Kubo導入", "desc": "Description of this phase"},\n'
        '    {"phase": "Phase 3", "title": "成果実感", "desc": "Description of this phase"},\n'
        '    {"phase": "Phase 4", "title": "スケール展開", "desc": "Description of this phase"}\n'
        "  ]\n"
        "}\n\n"
        "## TOP-LEVEL JSON SCHEMA:\n"
        "{\n"
        '  "email_subject": "A catchy, professional Japanese subject line containing Kubo",\n'
        '  "email_body_markdown": "Persuasive newsletter body in Japanese markdown. Include a clear CTA. Place [IMAGE_0] and [IMAGE_1] where the infographic cards should appear.",\n'
        '  "campaign_topic_slug": "short-lowercase-slug-with-hyphens-only",\n'
        '  "images": [ <image_object_0>, <image_object_1> ]\n'
        "}\n\n"
        "CRITICAL RULES:\n"
        "- The images array MUST have exactly 2 items with different types\n"
        "- All text must be natural, professional Japanese for B2B tech decision makers\n"
        "- Use CREATIVE, VARIED data — different stats, quotes, and metrics every time\n"
        "- Make the content feel fresh and topic-specific, not generic\n"
        "- ALL links MUST use standard Markdown syntax: [text](url) — never use [text][url] or [[text][url]\n"
        "- End the newsletter with a clear CTA linking to https://kubo.hexabase.io"
    )
    
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": _build_user_prompt()}
        ],
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0.7,
            "num_predict": 4096
        }
    }
    
    # call ollama chat API
    api_url = f"{ollama_url.rstrip('/')}/api/chat"
    response = requests.post(api_url, headers=headers, json=payload, timeout=600)
    response.raise_for_status()
    
    response_data = response.json()
    
    # Check if model returned a valid message
    if "message" not in response_data or "content" not in response_data.get("message", {}):
        print(f"\n=== OLLAMA RESPONSE MISSING MESSAGE FIELD ===")
        print(f"Full response: {json.dumps(response_data, indent=2, ensure_ascii=False)}")
        raise ValueError("Ollama returned response without message.content. The model may have failed to process the prompt.")
    
    message_content = response_data["message"]["content"]
    print(f"Ollama raw response length: {len(message_content)} characters")
    
    if not message_content or not message_content.strip():
        print(f"\n=== OLLAMA RETURNED EMPTY CONTENT ===")
        print(f"Full response keys: {list(response_data.keys())}")
        print(f"Done reason: {response_data.get('done_reason', 'unknown')}")
        print(f"Eval count: {response_data.get('eval_count', 'unknown')}")
        raise ValueError("Ollama returned empty content. The prompt may be too complex for this model.")
    
    # Parse output to verify it is valid JSON
    try:
        parsed_json = json.loads(message_content)
    except json.JSONDecodeError as jde:
        print("\n=== DEBUG: FAILED TO PARSE OLLAMA RESPONSE AS JSON ===")
        print(f"Content length: {len(message_content)}")
        print(f"First 500 chars: {message_content[:500]}")
        print(f"Last 500 chars: {message_content[-500:]}")
        print("======================================================")
        raise jde
    
    # Validate required fields
    images = parsed_json.get("images", [])
    body = parsed_json.get("email_body_markdown", "")
    
    if len(images) < 2:
        print(f"\n=== VALIDATION FAILED: Only {len(images)} image(s) generated, need 2 ===")
        raise ValueError(f"LLM generated {len(images)} image(s) but exactly 2 are required.")
    
    if len(body) < 300:
        print(f"\n=== VALIDATION FAILED: Body too short ({len(body)} chars), need 300+ ===")
        raise ValueError(f"LLM generated body with only {len(body)} characters, minimum 300 required.")
    
    print(f"Validation passed: {len(images)} images, {len(body)} char body.")
    print("Successfully generated newsletter and infographic data from Ollama.")
    return parsed_json

if __name__ == "__main__":
    try:
        content = generate_newsletter_content()
        print(json.dumps(content, indent=2, ensure_ascii=False))
    except Exception as e:
        print(f"Error occurred: {e}")
