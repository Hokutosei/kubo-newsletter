import os
import sys
import re
import traceback
from datetime import datetime
from dotenv import load_dotenv
from generator import generate_newsletter_content
from renderer import render_infographic
from mailer import send_newsletter_email

# Ensure stdout and stderr use UTF-8 on Windows terminal environments to handle Japanese characters safely
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

def main():
    print("==================================================")
    print(" Starting Kubo Automated Newsletter Pipeline PoC  ")
    print("==================================================")
    
    # 1. Load configuration
    load_dotenv()
    resend_api_key = os.getenv("RESEND_API_KEY")
    receiver_email = os.getenv("RECEIVER_EMAIL")
    
    if not resend_api_key:
        print("Error: RESEND_API_KEY is not configured in .env file.")
        sys.exit(1)
    if not receiver_email:
        print("Error: RECEIVER_EMAIL is not configured in .env file.")
        sys.exit(1)
        
    try:
        # Step 1: Content Generation (Ollama)
        print("\n--- Step 1: Generating Copy & Data via Ollama ---")
        content_data = generate_newsletter_content()
        
        subject = content_data.get("email_subject", "Kubo Newsletter Test")
        body_markdown = content_data.get("email_body_markdown", "")
        
        print(f"Subject: {subject}")
        
        # Step 2: Render Infographics (Playwright)
        print("\n--- Step 2: Rendering Infographic images ---")
        image_paths = []
        images_list = content_data.get("images", [])
        
        for idx, img_info in enumerate(images_list):
            out_path = os.path.abspath(os.path.join(os.path.dirname(__file__), f"infographic_{idx}.png"))
            print(f"Rendering image {idx} ({img_info.get('type')}) -> {out_path}...")
            render_infographic(img_info, out_path)
            image_paths.append(out_path)
        
        # Step 3: Send Email (Resend)
        print("\n--- Step 3: Sending email via Resend API ---")
        
        # Construct dynamic campaign name (e.g. kubo_2026-06_yaml-escape)
        raw_slug = content_data.get("campaign_topic_slug", "newsletter")
        # Sanitize slug: lowercase, keep only alphanumeric, hyphens, and underscores
        cleaned_slug = re.sub(r'[^a-z0-9-_]', '', raw_slug.lower().strip())
        if not cleaned_slug:
            cleaned_slug = "newsletter"
            
        date_str = datetime.now().strftime("%Y-%m")
        campaign_name = f"kubo_{date_str}_{cleaned_slug}"
        print(f"Constructed Campaign Name: {campaign_name}")
        
        send_newsletter_email(
            subject=subject,
            body_markdown=body_markdown,
            image_paths=image_paths,
            receiver_email=receiver_email,
            api_key=resend_api_key,
            campaign_name=campaign_name
        )
        
        print("\n==================================================")
        print(" SUCCESS: Newsletter workflow completed!          ")
        print(" Check your inbox at: " + receiver_email)
        print("==================================================")
        
    except Exception as e:
        print("\n==================================================")
        print(" PIPELINE FAILURE TRACEBACK:")
        print("==================================================")
        traceback.print_exc()
        print(f"\nError: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
