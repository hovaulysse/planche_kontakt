import os
import uuid
from flask import Flask, request, render_template, send_from_directory, jsonify
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import math
from werkzeug.utils import secure_filename
import re
import textwrap

# --- Configuration de l'Application ---
app = Flask(__name__)
BASE_DIR = Path(__file__).parent
UPLOAD_FOLDER = BASE_DIR / 'uploads'
OUTPUT_FOLDER = BASE_DIR / 'output'

FONT_FALLBACK_PDF = BASE_DIR / 'CabinetGrotesk-Extrabold.otf'
# La police de l'interface est maintenant dans static/fonts
FONT_INTERFACE_TITRE = BASE_DIR / 'static' / 'fonts' / 'KonstruktorRegular.otf'

DPI = 300

# S'assurer que les dossiers existent
UPLOAD_FOLDER.mkdir(exist_ok=True)
OUTPUT_FOLDER.mkdir(exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# --- GESTION DU SOUS-DOSSIER ---
APP_SUB_PATH = os.environ.get('APP_SUB_PATH', '')

# Définition des tailles de page (en MM)
PAGE_SIZES_MM = {
    "A5": (148, 210),
    "A4": (210, 297),
    "A3": (297, 420),
}

def mm_to_px(mm):
    """Convertit les millimètres en pixels à 300 DPI"""
    return int(mm / 25.4 * DPI)

def charger_police(font_path, taille_px):
    """Charge la police spécifiée ou une police par défaut."""
    try:
        print(f"[Debug] Tentative de chargement de la police : {font_path}")
        return ImageFont.truetype(str(font_path), size=int(taille_px))
    except IOError:
        print(f"ERREUR : Police '{font_path.name}' non trouvée ou invalide.")
        try:
            print(f"[Debug] Échec. Tentative de chargement du fallback : {FONT_FALLBACK_PDF}")
            return ImageFont.truetype(str(FONT_FALLBACK_PDF), size=int(taille_px))
        except IOError:
            print("ERREUR CRITIQUE : Fallback non trouvé. Utilisation de la police système.")
            return ImageFont.load_default()

# --- LOGIQUE DE REGROUPEMENT (CORRIGÉE) ---
def get_base_legend(filename_stem):
    """
    Extrait la partie 'base' de la légende pour le regroupement.
    CORRIGE : Gère les espaces, parenthèses, etc.
    Ex: "image (1)" -> "image"
        "image_1" -> "image"
        "image-1" -> "image"
    """
    match = re.match(r"^(.*)[\s_(-](\d+)[\s)]*$", filename_stem) 
    
    if match:
        return match.group(1).strip() # Retourne le nom de base (Groupe 1)
    
    return filename_stem.strip()

# FONCTION : Retour à la ligne
def wrap_text(draw, text, font, max_width, max_height, start_pos):
    """Dessine du texte avec retour à la ligne."""
    try:
        ascent, descent = font.getmetrics()
        line_height_with_spacing = (ascent + descent) * 1.4
    except (AttributeError, OSError): 
        try:
            line_height_with_spacing = int(font.size * 1.4)
        except Exception:
            line_height_with_spacing = 20
    
    if line_height_with_spacing <= 0: line_height_with_spacing = 20
    
    try:
        avg_char_width = font.getlength('abcdefghijklmnopqrstuvwxyz') / 26
        if avg_char_width == 0:
            avg_char_width = font.getlength('a') or (line_height_with_spacing / 2)
    except (OSError, AttributeError):
         avg_char_width = 10 

    if avg_char_width <= 0: avg_char_width = 10

    chars_per_line = int(max_width / (avg_char_width + 0.001))
    if chars_per_line == 0: chars_per_line = 1
    
    max_lines = int(max_height / (line_height_with_spacing + 0.001))
    if max_lines == 0: max_lines = 1
    
    wrapped_lines = textwrap.wrap(text, width=chars_per_line, replace_whitespace=True, drop_whitespace=True)
    
    x, y = start_pos
    
    for i, line in enumerate(wrapped_lines):
        if i >= max_lines:
            last_line_index = max(0, i-1)
            last_line_y = y + (last_line_index * line_height_with_spacing)
            draw.rectangle([(x, last_line_y), (x + max_width, last_line_y + line_height_with_spacing)], fill=(255,255,255))
            
            ellipsis_text = wrapped_lines[last_line_index]
            try:
                while font.getlength(ellipsis_text + "...") > max_width and len(ellipsis_text) > 0:
                    ellipsis_text = ellipsis_text[:-1]
            except OSError:
                ellipsis_text = "..."
                
            draw.text((x, last_line_y), ellipsis_text + "...", font=font, fill=(0,0,0))
            break
        
        draw.text((x, y + (i * line_height_with_spacing)), line, font=font, fill=(0,0,0))

# --- LOGIQUE DE GÉNÉRATION (FLUX) ---
def generer_planche(image_data_list, output_filename, params, chemin_police_utilisateur=None):
    """
    Génère le PDF en faisant couler les images.
    """
    
    # --- 1. Récupérer les paramètres ---
    try:
        page_size_key = params.get('pageSize', 'A4')
        orientation = params.get('orientation', 'portrait')
        
        if page_size_key == 'custom':
            page_largeur_mm = float(params.get('customWidth', 210))
            page_hauteur_mm = float(params.get('customHeight', 297))
        else:
            page_largeur_mm, page_hauteur_mm = PAGE_SIZES_MM.get(page_size_key)

        if orientation == 'landscape':
            page_largeur_mm, page_hauteur_mm = page_hauteur_mm, page_largeur_mm
            
        page_largeur_px = mm_to_px(page_largeur_mm)
        page_hauteur_px = mm_to_px(page_hauteur_mm)

        marge_mm = float(params.get('margin', 15))
        espace_h_mm = float(params.get('spacing_h', 5))
        espace_v_mm = float(params.get('spacing_v', 5))
        
        marge_px = mm_to_px(marge_mm)
        espace_h_px = mm_to_px(espace_h_mm)
        espace_v_px = mm_to_px(espace_v_mm)
        
        img_hauteur_mm = float(params.get('img_height', 50))
        img_hauteur_px = mm_to_px(img_hauteur_mm)

        taille_police_px = int(params.get('fontSize', 30))
        chemin_police_a_charger = chemin_police_utilisateur if chemin_police_utilisateur else FONT_FALLBACK_PDF
        police = charger_police(chemin_police_a_charger, taille_police_px)
        
        espace_legende_px = mm_to_px(15) 
        cell_hauteur_totale_px = img_hauteur_px + espace_legende_px

    except Exception as e:
        print(f"Erreur lors de la lecture des paramètres: {e}")
        return False, f"Erreur de paramètre: {e}", None

    # --- 2. Boucle de création des pages (Logique de Flux) ---
    pages_pdf = []
    
    page_actuelle = Image.new('RGB', (page_largeur_px, page_hauteur_px), (255, 255, 255))
    draw = ImageDraw.Draw(page_actuelle)
    
    current_x = marge_px
    current_y = marge_px
    hauteur_rangee_actuelle = cell_hauteur_totale_px 

    for i, (original_filename, img_path) in enumerate(image_data_list):
        try:
            with Image.open(img_path) as img:
                ratio = img.width / img.height
                img_largeur_px = int(img_hauteur_px * ratio)
                
                if current_x + img_largeur_px > (page_largeur_px - marge_px):
                    current_x = marge_px
                    current_y += hauteur_rangee_actuelle + espace_v_px
                    hauteur_rangee_actuelle = cell_hauteur_totale_px
                
                if current_y + cell_hauteur_totale_px > (page_hauteur_px - marge_px):
                    pages_pdf.append(page_actuelle)
                    page_actuelle = Image.new('RGB', (page_largeur_px, page_hauteur_px), (255, 255, 255))
                    draw = ImageDraw.Draw(page_actuelle)
                    current_x = marge_px
                    current_y = marge_px
                    hauteur_rangee_actuelle = cell_hauteur_totale_px

                img.thumbnail((img_largeur_px, img_hauteur_px), Image.Resampling.LANCZOS)
                page_actuelle.paste(img, (current_x, current_y))
                
                current_stem = Path(original_filename).stem 
                current_base_legend = get_base_legend(current_stem)
                
                next_base_legend = None
                if i + 1 < len(image_data_list):
                    next_original_filename = image_data_list[i+1][0]
                    next_base_legend = get_base_legend(Path(next_original_filename).stem)
                
                is_last_image_of_group = (current_base_legend != next_base_legend)
                is_last_image_overall = (i == len(image_data_list) - 1)

                if is_last_image_of_group or is_last_image_overall:
                    text_x_px = marge_px 
                    text_y_px = current_y + img_hauteur_px + mm_to_px(2)
                    text_max_width = page_largeur_px - (2 * marge_px)

                    wrap_text(
                        draw=draw,
                        text=current_base_legend,
                        font=police,
                        max_width=text_max_width,
                        max_height=espace_legende_px - mm_to_px(2),
                        start_pos=(text_x_px, text_y_px)
                    )
                
                current_x += img_largeur_px + espace_h_px

        except Exception as e:
            print(f"Erreur ouverture/dessin image {original_filename}: {e}")
            try:
                draw.line([(current_x, current_y), (current_x + 50, current_y + 50)], fill=(255,0,0), width=5)
                current_x += 50 + espace_h_px
            except Exception:
                pass 

    pages_pdf.append(page_actuelle)

    # --- 3. Sauvegarder le PDF et créer la preview ---
    if pages_pdf:
        try:
            full_output_path = OUTPUT_FOLDER / output_filename
            if not pages_pdf[0]:
                 return False, "Aucune page générée.", None

            pages_pdf[0].save(
                full_output_path,
                save_all=True,
                append_images=pages_pdf[1:],
                resolution=DPI
            )
            
            preview_filename = f"preview_{Path(output_filename).stem}.png"
            preview_image = pages_pdf[0].copy()
            preview_image.thumbnail((1000, 1000))
            preview_image.save(OUTPUT_FOLDER / preview_filename)
            
            return True, str(full_output_path), preview_filename
        
        except Exception as e:
            print(f"Erreur lors de la sauvegarde du PDF: {e}")
            return False, f"Erreur sauvegarde PDF: {e}", None
    else:
        return False, "Aucune image n'a été traitée.", None


# --- GESTION DES ROUTES AVEC SOUS-DOSSIER ---

@app.route(f'{APP_SUB_PATH}/')
def index():
    """Affiche la page web principale (index.html)."""
    return render_template('index.html', app_sub_path=APP_SUB_PATH)

# La route /fonts/ est supprimée, Flask gère /static automatiquement

@app.route(f'{APP_SUB_PATH}/generate', methods=['POST'])
def handle_generation():
    """Gère l'upload des fichiers et le lancement de la génération."""
    
    if 'images' not in request.files:
        return jsonify({"success": False, "error": "Aucun fichier"}), 400
        
    files = request.files.getlist('images')
    font_file = request.files.get('font_file')
    form_data = request.form
    
    image_paths_data = []
    chemin_police_temporaire = None
    session_id = str(uuid.uuid4())
    
    if font_file and font_file.filename:
        try:
            font_filename = secure_filename(font_file.filename)
            temp_font_path = UPLOAD_FOLDER / f"{session_id}_{font_filename}"
            font_file.save(temp_font_path)
            chemin_police_temporaire = temp_font_path
        except Exception as e:
            print(f"Erreur sauvegarde police : {e}")
    
    for idx, f in enumerate(files):
        if f and f.filename:
            original_filename = f.filename 
            safe_filename = secure_filename(original_filename)
            
            temp_filename = f"{session_id}_{idx}_{safe_filename}"
            save_path = UPLOAD_FOLDER / temp_filename
            f.save(save_path)
            
            image_paths_data.append((original_filename, save_path))

    image_paths_data.sort(key=lambda x: x[0])
    
    pdf_filename = f"planche_{session_id}.pdf"
    
    success, message, preview_filename = generer_planche(
        image_paths_data,
        pdf_filename, 
        form_data, 
        chemin_police_temporaire
    )
    
    # --- Nettoyage ---
    for _, path in image_paths_data:
        try: os.remove(path)
        except Exception as e: print(f"Erreur nettoyage image {path}: {e}")
    
    if chemin_police_temporaire:
        try: os.remove(chemin_police_temporaire)
        except Exception as e: print(f"Erreur nettoyage police {chemin_police_temporaire}: {e}")
            
    if success:
        return jsonify({
            "success": True, 
            "downloadUrl": f"download/{pdf_filename}",
            "previewUrl": f"preview/{preview_filename}" 
        })
    else:
        return jsonify({"success": False, "error": message}), 500


@app.route(f'{APP_SUB_PATH}/download/<filename>')
def download_file(filename):
    """Sert le fichier PDF final pour le téléchargement"""
    return send_from_directory(OUTPUT_FOLDER, filename, as_attachment=True)

@app.route(f'{APP_SUB_PATH}/preview/<filename>')
def preview_file(filename):
    """Sert le fichier PNG de preview pour l'affichage"""
    return send_from_directory(OUTPUT_FOLDER, filename, as_attachment=False)

# Pas de "if __name__ == '__main__':" pour gunicorn