import os
import base64
import requests

import re

_LINK_RE = re.compile(r'\[([^\]]+)\]\(([^)]+)\)')
_BAD_LINK_RE = re.compile(r'\[([^\]]+)\]\[([^\]]+)\](?:\[([^\]]+)\])?')

def _fix_malformed_links(text):
    """Fix malformed Markdown links like [text][url1][url2] into proper [text](url)."""
    def _replace_bad(match):
        link_text = match.group(1)
        url1 = match.group(2)
        url2 = match.group(3)
        # If url2 exists and looks like a real URL, use it; otherwise use url1
        if url2 and url2.startswith('http'):
            return f'[{link_text}]({url2})'
        # If url1 looks like a URL, use it
        if url1.startswith('http'):
            return f'[{link_text}]({url1})'
        # url1 is likely an image URL, url2 is the link
        if url2:
            return f'[{link_text}]({url2})'
        return match.group(0)  # leave as-is if can't determine
    return _BAD_LINK_RE.sub(_replace_bad, text)

def convert_markdown_to_html(md_text):
    # A simple, robust markdown-to-HTML converter.
    # Handles headers, paragraphs, bolding, links, images, and line breaks.
    html_lines = []
    lines = md_text.split("\n")
    in_list = False
    
    for line in lines:
        line = line.strip()
        if not line:
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append("<br/>")
            continue
        
        # Fix malformed links first
        line = _fix_malformed_links(line)
        
        # Parse images ![alt](url) -> <img>
        line = re.sub(
            r'!\[([^\]]*)\]\(([^)]+)\)',
            r'<img src="\2" alt="\1" style="width: 100%; max-width: 560px; height: auto; display: block; margin: 15px auto; border-radius: 6px;" />',
            line
        )
        
        # Parse links [text](url) -> <a>
        line = _LINK_RE.sub(
            r'<a href="\2" style="color: #FFCC00; text-decoration: underline;" target="_blank">\1</a>',
            line
        )
        
        # Parse bold text **bold**
        while "**" in line:
            line = line.replace("**", "<strong>", 1).replace("**", "</strong>", 1)
            
        # Headers
        if line.startswith("### "):
            html_lines.append(f"<h3 style='color: #FFCC00; font-size: 1.25rem; margin-top: 1.5rem; margin-bottom: 0.5rem;'>{line[4:]}</h3>")
        elif line.startswith("## "):
            html_lines.append(f"<h2 style='color: #FFCC00; font-size: 1.5rem; margin-top: 2rem; margin-bottom: 0.75rem; border-bottom: 1px solid #334155; padding-bottom: 0.25rem;'>{line[3:]}</h2>")
        elif line.startswith("# "):
            html_lines.append(f"<h1 style='color: #FFCC00; font-size: 1.75rem; margin-top: 2rem; margin-bottom: 1rem;'>{line[2:]}</h1>")
        # Bullet list items
        elif line.startswith("- ") or line.startswith("* "):
            if not in_list:
                html_lines.append("<ul style='padding-left: 1.5rem; margin-bottom: 1rem;'>")
                in_list = True
            html_lines.append(f"<li style='margin-bottom: 0.5rem;'>{line[2:]}</li>")
        else:
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append(f"<p style='margin-bottom: 1rem; color: #E2E8F0;'>{line}</p>")
            
    if in_list:
        html_lines.append("</ul>")
        
    return "\n".join(html_lines)

def upload_to_temp_host(image_path):
    print(f"Uploading infographic {image_path} to temporary public host...")
    url = "https://tmpfiles.org/api/v1/upload"
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Infographic image not found at: {image_path}")
        
    with open(image_path, "rb") as f:
        files = {"file": f}
        response = requests.post(url, files=files, timeout=30)
    response.raise_for_status()
    res_data = response.json()
    upload_url = res_data["data"]["url"]
    # Convert standard download page URL to direct raw image file URL
    direct_url = upload_url.replace("https://tmpfiles.org/", "https://tmpfiles.org/dl/")
    print(f"Temporary image URL generated: {direct_url}")
    return direct_url

def append_utm_to_links(html_content, campaign_name):
    # Regex to capture all href attributes containing kubo.hexabase.io
    # Example: href="https://kubo.hexabase.io" or href="https://kubo.hexabase.io/blog/ja/xxx"
    pattern = r'href="(https?://(?:[a-zA-Z0-9-]+\.)?kubo\.hexabase\.io[^"]*)"'
    
    def replace_link(match):
        url = match.group(1)
        utm_params = f"utm_source=mailmagazine&utm_medium=email&utm_campaign={campaign_name}"
        
        # Check if URL already has query parameters
        if "?" in url:
            new_url = f"{url}&{utm_params}"
        else:
            new_url = f"{url}?{utm_params}"
        
        print(f"UTM Applied: {url} -> {new_url}")
        return f'href="{new_url}"'
        
    return re.sub(pattern, replace_link, html_content)

def send_newsletter_email(subject, body_markdown, image_paths, receiver_email, api_key, campaign_name):
    # 1. Upload all generated images to temporary public host to get direct links
    image_urls = []
    for i, path in enumerate(image_paths):
        url = upload_to_temp_host(path)
        image_urls.append(url)
        
    url = "https://api.resend.com/emails"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    # 2. Compile HTML body from markdown
    html_body = convert_markdown_to_html(body_markdown)
    
    # 3. Replace placeholders like [IMAGE_0], [IMAGE_1] with respective image tags
    for i, url_link in enumerate(image_urls):
        placeholder = f"[IMAGE_{i}]"
        img_html = f'<img src="{url_link}" alt="Kubo Infographic {i}" style="width: 100%; max-width: 560px; height: auto; display: block; margin: 25px auto; border-radius: 6px; border: 1px solid #334155; box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);" />'
        
        # Replace <p>[IMAGE_i]</p> first (if wrapped by markdown parser), then the raw placeholder
        p_placeholder = f"<p>{placeholder}</p>"
        if p_placeholder in html_body:
            html_body = html_body.replace(p_placeholder, img_html)
        else:
            html_body = html_body.replace(placeholder, img_html)
    
    email_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8">
      <title>{subject}</title>
    </head>
    <body style="background-color: #05070C; color: #E2E8F0; font-family: 'Helvetica Neue', Helvetica, Arial, 'Hiragino Kaku Gothic ProN', Meiryo, sans-serif; line-height: 1.6; margin: 0; padding: 20px;">
      <table border="0" cellpadding="0" cellspacing="0" width="100%" style="max-width: 600px; margin: 0 auto; background-color: #0B0F19; border: 1px solid #1E293B; border-radius: 8px; overflow: hidden;">
        <!-- Text Body content (with dynamically embedded images) -->
        <tr>
          <td style="padding: 30px 30px; font-size: 15px; color: #E2E8F0;">
            {html_body}
          </td>
        </tr>
        
        <!-- Footer -->
        <tr>
          <td align="center" style="padding: 20px; background-color: #05070C; border-top: 1px solid #1E293B; font-size: 11px; color: #64748B;">
            <p style="margin: 0;">本メールは「Kubo」の自動配信メールテストです。</p>
            <p style="margin: 5px 0 0 0;">© Hexabase, Inc. All rights reserved.</p>
          </td>
        </tr>
      </table>
    </body>
    </html>
    """
    
    # 4. Append UTM parameters to all kubo.hexabase.io links in the compiled HTML
    print(f"Applying UTM tracking parameters for campaign: {campaign_name}...")
    email_html = append_utm_to_links(email_html, campaign_name)
    
    payload = {
        "from": os.environ.get("SENDER_EMAIL", "Kubo Newsletter <newsletter@hexabase.com>"),
        "to": [receiver_email],
        "subject": subject,
        "html": email_html
    }
    
    print(f"Sending email request to Resend API for target: {receiver_email}")
    response = requests.post(url, headers=headers, json=payload, timeout=30)
    response.raise_for_status()
    
    result = response.json()
    print(f"Successfully sent! Resend API response: {result}")
    return result

if __name__ == "__main__":
    # Test stub
    import dotenv
    dotenv.load_dotenv()
    
    test_subject = "【Kubo Test】コンテナ運用の課題を解決する"
    test_body = """
    ## Kubernetes運用でお悩みですか？
    
    従来のコンテナ構築・運用では、複雑な**YAMLの管理**や、構築に数日から1週間かかることが大きな負担になっていました。
    
    ### Kuboの解決策
    - **YAML不要の直感的GUI設計**
    - **15分以内**の自動クラスタープロビジョニング
    - 運用管理コストの大幅削減
    
    まずは弊社のデモをお試しください。
    """
    
    # Assumes a 'test_infographic.png' exists in local directory from running renderer.py
    api_key = os.getenv("RESEND_API_KEY")
    receiver = os.getenv("RECEIVER_EMAIL")
    
    if api_key and receiver:
        if os.path.exists("test_infographic.png"):
            send_newsletter_email(test_subject, test_body, "test_infographic.png", receiver, api_key)
        else:
            print("Please run renderer.py first to generate 'test_infographic.png'.")
    else:
        print("Please configure .env with RESEND_API_KEY and RECEIVER_EMAIL.")
