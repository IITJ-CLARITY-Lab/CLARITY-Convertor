

import os
import base64
import requests
import json
import argparse
from pathlib import Path
from pdf2image import convert_from_path

# --- Configuration ---
MODEL_NAME = "llama3.2-vision:11b"
# MODEL_NAME = "moondream:1.8b"
OLLAMA_API_URL = "http://localhost:11434/api/generate"

# --- New Prompt for JSON Output ---
PROMPT_TEXT = """You are an expert slide analyzer and a meticulous LaTeX formatter. Your task is to analyze the provided image of a presentation slide and extract its content into a strictly defined JSON structure.

**CRITICAL INSTRUCTIONS FOR JSON STRUCTURE AND LATEX GENERATION:**
1.  **JSON Output Only:** The entire output MUST be a single, valid JSON object. Do not include any explanations, comments, or surrounding text.
2.  **Strict Top-Level Keys:** The JSON object MUST contain ONLY the following top-level keys:
    *   `"page_title"`: (string) The main title of the slide in LaTeX.
    *   `"sub_heading"`: (string, optional) Any sub-headings on the slide in LaTeX. If none, omit this key.
    *   `"page_text"`: (string, optional) All general body text, including bullet points and numbered lists, formatted in LaTeX. If none, omit this key.
    *   `"equations"`: (object, optional) An object containing all mathematical equations, **strictly using mathematical terminology (be it code, pseudocode or actual equations)**. If none, omit this key.
3.  **"equations" Object Structure:** If the `"equations"` key is present, its value MUST be an object where keys are sequential numbers (e.g., "1", "2", "3") corresponding to distinct equations, pseudo-code blocks, or algorithms on the slide. Each numbered key's value MUST be an object with two keys:
    *   `"latex"`: The complete, syntactically correct LaTeX representation of the equation/pseudo-code, including all necessary environments (e.g., `\begin{equation}`).
    *   `"text"`: The *exact plain text representation* of the equation/pseudo-code, with **NO LaTeX commands or special characters**.
4.  **LaTeX Formatting Rules:**
    *   **No `\begin{code}` or similar environments.**
    *   **Bullet Points:** If present, format them within `page_text` using `\begin{itemize}` and `\item`. Each bullet point should be treated as a separate paragraph.
    *   **Numbered Lists:** If present, format them within `page_text` using `\begin{enumerate}` and `\item`, ensuring the numbering is 1, 2, 3, etc.
    *   **Ensure all backslashes are present and correct.**
    *   **Extract Exact Text:** Accurately extract the exact text content as it appears on the slide for all LaTeX values.
5.  **Omit Empty Keys:** If a top-level key (e.g., `sub_heading`, `page_text`, `equations`) has no content, it MUST be omitted from the JSON output.

Example Output Structure:
{
  "page_title": "\section*{Slide Title}",
  "page_text": "\begin{itemize}\item First item.\item Second item.\end{itemize}\par This is some body text.\par\begin{enumerate}\item First numbered item.\item Second numbered item.\end{enumerate}",
  "equations": {
    "1": {
      "latex": "\begin{equation} y = mx + c \end{equation}",
      "text": "y = mx + c"
    },
    "2": {
      "latex": "\begin{equation} \text{function DrawLine(x1, y1)} \end{text} \end{equation}",
      "text": "function DrawLine(x1, y1)"
    }
  }
}
"""

# --- Logging Setup ---
def log_info(message):
    print(f"[INFO] {message}")

def log_error(message):
    print(f"[ERROR] {message}")

def log_debug(message):
    print(f"[DEBUG] {message}")

def encode_image_to_base64(filepath):
    """Reads an image and encodes it to a Base64 string."""
    try:
        with open(filepath, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode('utf-8')
    except FileNotFoundError:
        log_error(f"Image file not found at {filepath}")
        return None

def get_image_from_pdf_page(pdf_path, page_number, temp_dir):
    """Converts a specific page of a PDF to an image and returns its path."""
    log_info(f"Converting page {page_number} of PDF '{pdf_path}' to an image...")
    try:
        # Use first_page and last_page to target a single page (pages are 1-indexed)
        images = convert_from_path(
            pdf_path,
            output_folder=temp_dir,
            fmt='png',
            first_page=page_number,
            last_page=page_number
        )
        
        if not images:
            log_error(f"Could not generate an image for page {page_number}. The page may not exist.")
            return None
        
        # Since we save the file ourselves, we can control the name
        image = images[0]
        image_path = os.path.join(temp_dir, f'page_{page_number}.png')
        image.save(image_path, 'PNG')
        
        log_info(f"Successfully saved image for page {page_number} to '{image_path}'")
        return image_path

    except Exception as e:
        log_error(f"Failed to convert PDF page: {e}")
        if "No such file or directory: 'pdftoppm'" in str(e):
            log_error("Critical dependency missing: Poppler. On macOS, run: brew install poppler")
        return None

def get_json_from_image(image_path):
    """Sends an image to Ollama and returns the JSON output as a string."""
    log_info(f"Processing image '{Path(image_path).name}' to generate JSON...")
    
    base64_image = encode_image_to_base64(image_path)
    if not base64_image:
        return None

    payload = {
        "model": MODEL_NAME,
        "prompt": PROMPT_TEXT,
        "images": [base64_image],
        "stream": False,
        "format": "json" # Request JSON format from Ollama
    }

    try:
        log_info("Sending request to Ollama...")
        response = requests.post(OLLAMA_API_URL, json=payload, timeout=600)
        response.raise_for_status()
        log_info("Response received from Ollama.")
        
        # The response from Ollama with format=json is a JSON object with the response string inside
        response_data = response.json()
        return response_data.get("response", "{}") # Return the JSON string

    except requests.exceptions.RequestException as e:
        log_error(f"API call failed: {e}")
        return None

def main():
    """Main function to convert a single PDF page to a structured JSON file."""
    parser = argparse.ArgumentParser(description="Convert a single PDF page to a structured LaTeX JSON file.")
    parser.add_argument("input_file", type=str, help="Path to the input PDF file.")
    parser.add_argument("page_number", type=int, help="The specific page number to convert.")
    parser.add_argument("--output", type=str, help="Optional: Name of the output JSON file.")
    args = parser.parse_args()

    input_path = Path(args.input_file)
    
    # Determine output path
    if args.output:
        output_path = Path(args.output)
    else:
        output_path = Path(f"{input_path.stem}_page_{args.page_number}_output.json")

    image_dir = "generated_images"
    os.makedirs(image_dir, exist_ok=True)

    if not input_path.exists():
        log_error(f"Input file not found: {input_path}")
        return

    # 1. Convert the specific PDF page to an image
    image_path = get_image_from_pdf_page(str(input_path), args.page_number, image_dir)
    if not image_path:
        log_error("Aborting due to image conversion failure.")
        return

    # 2. Get the JSON output from the image
    json_string = get_json_from_image(image_path)
    if not json_string:
        log_error("Aborting due to failure in JSON generation from image.")
        return

    # 3. Parse and save the JSON to a file
    try:
        log_info(f"Attempting to parse the generated JSON string.")
        # The response itself is a string that needs to be loaded into a JSON object
        json_data = json.loads(json_string)
        
        log_info(f"Saving the structured JSON to '{output_path}'")
        with open(output_path, "w") as f:
            json.dump(json_data, f, indent=4) # Pretty-print the JSON
            
        log_info(f"Processing complete. Output saved to '{output_path}'.")

    except json.JSONDecodeError as e:
        log_error(f"Failed to decode JSON from the model's response: {e}")
        log_error("The model did not return a valid JSON object. Saving raw response for debugging.")
        debug_path = output_path.with_suffix('.raw.txt')
        with open(debug_path, "w") as f:
            f.write(json_string)
        log_error(f"Raw response saved to '{debug_path}'")

if __name__ == "__main__":
    main()
