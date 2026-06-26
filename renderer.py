import os
import sys
import random
from jinja2 import Template
from playwright.sync_api import sync_playwright

# Ensure stdout and stderr use UTF-8 on Windows terminal environments
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

def render_infographic(data, output_image_path="infographic.png"):
    print("Starting infographic rendering process...")
    
    # Inject a random color theme if not already set
    if "theme" not in data:
        data["theme"] = random.choice(["gold", "cyan", "violet", "emerald", "rose"])
    
    # 1. Load the Jinja2 template
    template_path = os.path.join(os.path.dirname(__file__), "template.html")
    with open(template_path, "r", encoding="utf-8") as f:
        template_content = f.read()
    
    # 2. Compile template with data
    template = Template(template_content)
    rendered_html = template.render(**data)
    
    # 3. Write rendered HTML to a temporary file
    temp_html_path = os.path.join(os.path.dirname(__file__), "temp_render.html")
    with open(temp_html_path, "w", encoding="utf-8") as f:
        f.write(rendered_html)
    
    abs_temp_path = os.path.abspath(temp_html_path)
    file_url = f"file:///{abs_temp_path.replace('\\', '/')}"
    print(f"Temporary HTML written to: {abs_temp_path}")
    
    # 4. Use Playwright to screenshot the template
    try:
        with sync_playwright() as p:
            print("Launching headless browser...")
            browser = p.chromium.launch()
            
            # Setup page with high-res viewport size
            page = browser.new_page(viewport={"width": 1280, "height": 850})
            
            print(f"Loading page: {file_url}")
            page.goto(file_url)
            
            # Wait for network idle to ensure Tailwind CSS and Fonts load
            print("Waiting for page assets and fonts to load...")
            page.wait_for_load_state("networkidle")
            
            # Select the main infographic element
            infographic_element = page.query_selector("#infographic")
            if not infographic_element:
                raise Exception("Could not find the element with ID '#infographic' in the template.")
            
            # Capture the screenshot of the element
            print(f"Capturing screenshot of #infographic to {output_image_path}...")
            infographic_element.screenshot(
                path=output_image_path,
                type="png",
                omit_background=True
            )
            
            browser.close()
            print("Rendering complete!")
            
    finally:
        # Clean up temporary HTML file
        if os.path.exists(temp_html_path):
            os.remove(temp_html_path)
            print("Cleaned up temporary HTML file.")

if __name__ == "__main__":
    # Test rendering both infographic types
    metrics_data = {
        "type": "metrics",
        "title": "「YAML地獄」に、終止符を。",
        "subtitle": "Kuboが切り拓く、AI時代の自動化Kubernetes基盤",
        "metrics": {
            "before_label": "従来のK8s構築・運用",
            "before_time": "3日〜1週間",
            "before_yaml": "数千行のYAML手書き",
            "before_cost": "高度な専門SREエンジニアが必要",
            "after_label": "Kuboによるコンテナ構築",
            "after_time": "15分以下 (ボタン一つ)",
            "after_yaml": "0行 (YAML管理不要)",
            "after_cost": "直感的なGUIによる自動管理"
        }
    }
    
    workflow_data = {
        "type": "workflow",
        "title": "Kuboのシームレスな展開プロセス",
        "subtitle": "インフラ構築から運用開始までを自動化",
        "flowchart_steps": [
            {"step": "1", "title": "ワンクリック起動", "desc": "複雑なYAML不要でクラスターを立ち上げ"},
            {"step": "2", "title": "AI連携 & セキュア管理", "desc": "セキュリティとデータ主権を自動適用"},
            {"step": "3", "title": "運用自動化", "desc": "インフラ管理をGUIで誰でも直感的に"}
        ]
    }
    
    render_infographic(metrics_data, "test_metrics.png")
    render_infographic(workflow_data, "test_workflow.png")

