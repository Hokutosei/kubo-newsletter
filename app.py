import os
import sys
import re
import json
import traceback
import asyncio
from datetime import datetime
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from dotenv import load_dotenv

from generator import generate_newsletter_content
from renderer import render_infographic
from mailer import send_newsletter_email, convert_markdown_to_html, upload_to_temp_host, append_utm_to_links
from database import (
    init_db as db_init,
    save_history as db_save_history,
    load_history_list as db_load_history_list,
    load_history_entry as db_load_history_entry,
    delete_history_entry as db_delete_history_entry,
    check_db_health,
)

# Ensure stdout/stderr use UTF-8
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

load_dotenv()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database on startup."""
    try:
        await asyncio.to_thread(db_init)
    except Exception as e:
        print(f"WARNING: Database initialization failed: {e}")
        print("App will start but history features may not work until DB is available.")
    yield


app = FastAPI(title="Kubo Newsletter Generator", lifespan=lifespan)

# Mount static files for generated images
BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Templates
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# In-memory storage for current session data
session_data = {
    "content": None,
    "image_paths": [],
    "subject": None,
    "body_html": None,
    "campaign_name": None,
    "body_markdown": None,
}


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Main layout page"""
    return templates.TemplateResponse("base.html", {
        "request": request,
        "active_page": "generator"
    })


@app.get("/partials/generator", response_class=HTMLResponse)
async def generator_partial(request: Request):
    """Generator view partial"""
    return templates.TemplateResponse("partials/generator.html", {
        "request": request,
        "has_content": session_data["content"] is not None,
    })


@app.get("/partials/history", response_class=HTMLResponse)
async def history_partial(request: Request):
    """History view partial — lists past generated newsletters from DB."""
    entries = await asyncio.to_thread(db_load_history_list)
    return templates.TemplateResponse("partials/history.html", {
        "request": request,
        "entries": entries,
    })


@app.get("/partials/history/{entry_id}", response_class=HTMLResponse)
async def history_detail_partial(request: Request, entry_id: str):
    """History detail view — shows a single past newsletter from DB."""
    entry = await asyncio.to_thread(db_load_history_entry, entry_id)
    if not entry:
        return templates.TemplateResponse("partials/status.html", {
            "request": request,
            "success": False,
            "message": f"History entry '{entry_id}' not found.",
        })
    return templates.TemplateResponse("partials/history_detail.html", {
        "request": request,
        "entry": entry,
    })


@app.post("/history/{entry_id}/load", response_class=HTMLResponse)
async def history_load(request: Request, entry_id: str):
    """Load a history entry into the current session for re-sending."""
    entry = await asyncio.to_thread(db_load_history_entry, entry_id)
    if not entry:
        return templates.TemplateResponse("partials/status.html", {
            "request": request,
            "success": False,
            "message": f"History entry '{entry_id}' not found.",
        })
    # Restore into session
    session_data["subject"] = entry["subject"]
    session_data["body_html"] = entry["body_html"]
    session_data["body_markdown"] = entry["body_markdown"]
    session_data["campaign_name"] = entry["campaign_name"]
    session_data["content"] = {"email_subject": entry["subject"]}
    session_data["image_paths"] = entry.get("image_paths", [])
    
    return templates.TemplateResponse("partials/status.html", {
        "request": request,
        "success": True,
        "message": f"Loaded '{entry['subject']}' into session. Switch to Generator to validate/send.",
    })


@app.post("/history/{entry_id}/delete", response_class=HTMLResponse)
async def history_delete(request: Request, entry_id: str):
    """Delete a history entry from DB."""
    await asyncio.to_thread(db_delete_history_entry, entry_id)
    entries = await asyncio.to_thread(db_load_history_list)
    return templates.TemplateResponse("partials/history.html", {
        "request": request,
        "entries": entries,
    })


@app.get("/partials/settings", response_class=HTMLResponse)
async def settings_partial(request: Request):
    """Settings view partial"""
    return templates.TemplateResponse("partials/settings.html", {
        "request": request,
        "receiver_email": os.getenv("RECEIVER_EMAIL", ""),
        "sender_email": os.getenv("SENDER_EMAIL", "newsletter@hexabase.com"),
        "ollama_model": os.getenv("OLLAMA_MODEL", "qwen3.5:4b"),
        "ollama_url": os.getenv("OLLAMA_BASE_URL", ""),
        "db_host": os.getenv("DB_HOST", ""),
        "db_port": os.getenv("DB_PORT", ""),
        "db_name": os.getenv("DB_NAME", ""),
    })


def _generate_with_retry(max_retries=3):
    """Retry newsletter generation up to max_retries times on failure."""
    last_error = None
    for attempt in range(max_retries + 1):
        try:
            if attempt > 0:
                print(f"Retry attempt {attempt}/{max_retries}...")
            return generate_newsletter_content()
        except (ValueError, json.JSONDecodeError) as e:
            last_error = e
            print(f"Generation attempt {attempt + 1} failed: {e}")
            if attempt < max_retries:
                print("Retrying with fresh random seed...")
    raise last_error


@app.post("/generate", response_class=HTMLResponse)
async def generate(request: Request):
    """Generate newsletter content via Ollama + render infographics"""
    try:
        # Step 1: Generate content with retry (run sync call in thread pool)
        content_data = await asyncio.to_thread(_generate_with_retry)
        
        subject = content_data.get("email_subject", "Kubo Newsletter Test")
        body_markdown = content_data.get("email_body_markdown", "")
        
        # Step 2: Render infographics (run sync Playwright calls in thread pool)
        image_paths = []
        images_list = content_data.get("images", [])
        
        for idx, img_info in enumerate(images_list):
            out_path = str(STATIC_DIR / f"infographic_{idx}.png")
            await asyncio.to_thread(render_infographic, img_info, out_path)
            image_paths.append(f"/static/infographic_{idx}.png")
        
        # Step 3: Build preview HTML
        body_html = convert_markdown_to_html(body_markdown)
        
        # Construct campaign name early so we can apply UTM tags to preview
        raw_slug = content_data.get("campaign_topic_slug", "newsletter")
        cleaned_slug = re.sub(r'[^a-z0-9-_]', '', raw_slug.lower().strip())
        if not cleaned_slug:
            cleaned_slug = "newsletter"
        date_str = datetime.now().strftime("%Y-%m")
        campaign_name = f"kubo_{date_str}_{cleaned_slug}"
        
        # Replace image placeholders with local static paths
        for i, img_url in enumerate(image_paths):
            placeholder = f"[IMAGE_{i}]"
            img_html = f'<img src="{img_url}" alt="Kubo Infographic {i}" style="width: 100%; max-width: 560px; height: auto; display: block; margin: 25px auto; border-radius: 6px; border: 1px solid #334155;" />'
            p_placeholder = f"<p>{placeholder}</p>"
            if p_placeholder in body_html:
                body_html = body_html.replace(p_placeholder, img_html)
            else:
                body_html = body_html.replace(placeholder, img_html)
        
        # Apply UTM tracking parameters to kubo.hexabase.io links in preview
        body_html = append_utm_to_links(body_html, campaign_name)
        
        # Store in session
        session_data["content"] = content_data
        session_data["image_paths"] = [str(STATIC_DIR / f"infographic_{i}.png") for i in range(len(image_paths))]
        session_data["subject"] = subject
        session_data["body_html"] = body_html
        session_data["campaign_name"] = campaign_name
        session_data["body_markdown"] = body_markdown
        
        # Save to history (DB)
        entry_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        await asyncio.to_thread(
            db_save_history,
            entry_id=entry_id,
            subject=subject,
            campaign_name=campaign_name,
            body_markdown=body_markdown,
            body_html=body_html,
            image_paths=image_paths,
        )
        
        return templates.TemplateResponse("partials/preview.html", {
            "request": request,
            "subject": subject,
            "body_html": body_html,
            "image_paths": image_paths,
            "campaign_name": campaign_name,
            "success": True,
        })
        
    except Exception as e:
        traceback.print_exc()
        return templates.TemplateResponse("partials/preview.html", {
            "request": request,
            "error": str(e),
            "success": False,
        })


@app.post("/clear", response_class=HTMLResponse)
async def clear(request: Request):
    """Clear current session data and reset preview area."""
    session_data["content"] = None
    session_data["image_paths"] = []
    session_data["subject"] = None
    session_data["body_html"] = None
    session_data["campaign_name"] = None
    session_data["body_markdown"] = None
    return templates.TemplateResponse("partials/generator_empty.html", {
        "request": request,
    })


@app.post("/history/{entry_id}/send-validate", response_class=HTMLResponse)
async def history_send_validate(request: Request, entry_id: str):
    """Send a history entry directly to devops@hexabase.com."""
    return await _send_history_entry(request, entry_id, "devops@hexabase.com")


@app.post("/history/{entry_id}/send-custom", response_class=HTMLResponse)
async def history_send_custom(request: Request, entry_id: str, email: str = Form(...)):
    """Send a history entry to a custom email address."""
    return await _send_history_entry(request, entry_id, email)


async def _send_history_entry(request: Request, entry_id: str, target_email: str):
    """Helper to send a history entry directly from DB."""
    try:
        entry = await asyncio.to_thread(db_load_history_entry, entry_id)
        if not entry:
            raise Exception(f"History entry '{entry_id}' not found.")
        
        api_key = os.getenv("RESEND_API_KEY")
        if not api_key:
            raise Exception("RESEND_API_KEY not configured in .env")
        
        # Reconstruct absolute image paths from stored /static/ paths
        stored_paths = entry.get("image_paths", [])
        abs_paths = [str(STATIC_DIR / p.replace("/static/", "")) for p in stored_paths]
        
        send_newsletter_email(
            subject=entry["subject"],
            body_markdown=entry["body_markdown"],
            image_paths=abs_paths,
            receiver_email=target_email,
            api_key=api_key,
            campaign_name=entry["campaign_name"],
        )
        
        return templates.TemplateResponse("partials/status.html", {
            "request": request,
            "success": True,
            "message": f"Email sent successfully to {target_email}",
        })
    except Exception as e:
        traceback.print_exc()
        return templates.TemplateResponse("partials/status.html", {
            "request": request,
            "success": False,
            "message": f"Failed to send: {e}",
        })


@app.post("/validate", response_class=HTMLResponse)
async def validate(request: Request):
    """Send test email to devops@hexabase.com"""
    try:
        if not session_data["content"]:
            raise Exception("No content generated yet. Please generate first.")
        
        api_key = os.getenv("RESEND_API_KEY")
        if not api_key:
            raise Exception("RESEND_API_KEY not configured in .env")
        
        target_email = "devops@hexabase.com"
        
        send_newsletter_email(
            subject=session_data["subject"],
            body_markdown=session_data["body_markdown"],
            image_paths=session_data["image_paths"],
            receiver_email=target_email,
            api_key=api_key,
            campaign_name=session_data["campaign_name"],
        )
        
        return templates.TemplateResponse("partials/status.html", {
            "request": request,
            "success": True,
            "message": f"Email sent successfully to {target_email}",
        })
        
    except Exception as e:
        traceback.print_exc()
        return templates.TemplateResponse("partials/status.html", {
            "request": request,
            "success": False,
            "message": f"Failed to send: {e}",
        })


@app.post("/send-custom", response_class=HTMLResponse)
async def send_custom(request: Request, email: str = Form(...)):
    """Send email to a custom address"""
    try:
        if not session_data["content"]:
            raise Exception("No content generated yet. Please generate first.")
        
        api_key = os.getenv("RESEND_API_KEY")
        if not api_key:
            raise Exception("RESEND_API_KEY not configured in .env")
        
        send_newsletter_email(
            subject=session_data["subject"],
            body_markdown=session_data["body_markdown"],
            image_paths=session_data["image_paths"],
            receiver_email=email,
            api_key=api_key,
            campaign_name=session_data["campaign_name"],
        )
        
        return templates.TemplateResponse("partials/status.html", {
            "request": request,
            "success": True,
            "message": f"Email sent successfully to {email}",
        })
        
    except Exception as e:
        traceback.print_exc()
        return templates.TemplateResponse("partials/status.html", {
            "request": request,
            "success": False,
            "message": f"Failed to send: {e}",
        })


@app.get("/api/db-health")
async def db_health():
    """Quick database connectivity check."""
    healthy = await asyncio.to_thread(check_db_health)
    return {"status": "ok" if healthy else "error", "connected": healthy}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, timeout_keep_alive=660)
