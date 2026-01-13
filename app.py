#!/usr/bin/env python
# coding: utf-8

"""
IATA Cargo Invoice Extractor - Professional Web Application
Backend Flask avec toutes les fonctionnalités
"""

from flask import Flask, render_template, request, jsonify, send_file, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename
import os
import sys
from pathlib import Path
from datetime import datetime
import warnings
import platform
import shutil
import json
import threading
import time

# Imports pour PDF et OCR
import fitz
import cv2
import numpy as np
import pytesseract
from PIL import Image
import pandas as pd
import re

warnings.filterwarnings('ignore')

# Configuration Flask
app = Flask(__name__)
app.config['SECRET_KEY'] = 'iata-extractor-2026'
app.config['MAX_CONTENT_LENGTH'] = 200 * 1024 * 1024  # 200MB max
app.config['UPLOAD_FOLDER'] = Path('static/uploads')
app.config['UPLOAD_FOLDER'].mkdir(parents=True, exist_ok=True)

CORS(app)

# Session storage
sessions = {}
processing_status = {}

# ============================================================================= 
# CONFIGURATION TESSERACT
# ============================================================================= 

def configure_tesseract():
    """Configure automatiquement Tesseract"""
    possible_paths_windows = [
        r'C:\Program Files\Tesseract-OCR\tesseract.exe',
        r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
    ]
    
    possible_paths_unix = [
        '/usr/bin/tesseract',
        '/usr/local/bin/tesseract',
    ]
    
    system = platform.system()
    paths = possible_paths_windows if system == 'Windows' else possible_paths_unix
    
    try:
        pytesseract.get_tesseract_version()
        return True, "Tesseract OK"
    except:
        pass
    
    for path in paths:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            try:
                pytesseract.get_tesseract_version()
                return True, f"Tesseract: {path}"
            except:
                continue
    
    return False, "Tesseract non installé"

TESSERACT_OK, TESSERACT_MSG = configure_tesseract()
print(f"✅ {TESSERACT_MSG}")

# ============================================================================= 
# CLASSES DE TRAITEMENT
# ============================================================================= 

class PDFToImageConverter:
    def __init__(self, pdf_path: str, output_folder: str, dpi: int = 200):
        self.pdf_path = Path(pdf_path)
        self.output_folder = Path(output_folder)
        self.dpi = dpi
        self.zoom = dpi / 72
        self.output_folder.mkdir(parents=True, exist_ok=True)
    
    def get_page_count(self) -> int:
        try:
            doc = fitz.open(self.pdf_path)
            count = len(doc)
            doc.close()
            return count
        except:
            return 0
    
    def convert_pages(self, pages: list, callback=None) -> list:
        image_paths = []
        
        try:
            doc = fitz.open(self.pdf_path)
            
            for i, page_num in enumerate(pages):
                try:
                    if callback:
                        callback(f"Conversion page {page_num}...", (i + 1) / len(pages) * 30)
                    
                    page = doc[page_num - 1]
                    mat = fitz.Matrix(self.zoom, self.zoom)
                    pix = page.get_pixmap(matrix=mat)
                    
                    image_name = f"{self.pdf_path.stem}_page{page_num}.png"
                    image_path = self.output_folder / image_name
                    
                    pix.save(image_path)
                    image_paths.append(str(image_path))
                    
                except Exception as e:
                    print(f"Erreur page {page_num}: {e}")
            
            doc.close()
            
        except Exception as e:
            print(f"Erreur PDF: {e}")
        
        return image_paths

class IATAExtractorComplete:
    def __init__(self, image_path: str):
        self.image_path = image_path
        self.pdf_origin = Path(image_path).stem
    
    def enhance_image(self):
        image = cv2.imread(self.image_path)
        if image is None:
            raise ValueError(f"Impossible de charger: {self.image_path}")
        
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        scale = 4.0
        upscaled = cv2.resize(gray, (int(gray.shape[1] * scale), int(gray.shape[0] * scale)), interpolation=cv2.INTER_CUBIC)
        denoised = cv2.fastNlMeansDenoising(upscaled, None, h=15, templateWindowSize=7, searchWindowSize=25)
        clahe = cv2.createCLAHE(clipLimit=4.0, tileGridSize=(16, 16))
        enhanced = clahe.apply(denoised)
        normalized = cv2.normalize(enhanced, None, 0, 255, cv2.NORM_MINMAX)
        _, binary = cv2.threshold(normalized, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        return binary
    
    def extract_header_region(self):
        image = cv2.imread(self.image_path)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        height = gray.shape[0]
        header = gray[0:int(height * 0.25), :]
        scale = 5.0
        upscaled = cv2.resize(header, (int(header.shape[1] * scale), int(header.shape[0] * scale)), interpolation=cv2.INTER_CUBIC)
        denoised = cv2.fastNlMeansDenoising(upscaled, None, h=20, templateWindowSize=7, searchWindowSize=31)
        clahe = cv2.createCLAHE(clipLimit=5.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(denoised)
        _, binary = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return binary
    
    def extract_top_right_region(self):
        image = cv2.imread(self.image_path)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        height, width = gray.shape
        top_right = gray[0:int(height * 0.25), int(width * 0.40):]
        scale = 6.0
        upscaled = cv2.resize(top_right, (int(top_right.shape[1] * scale), int(top_right.shape[0] * scale)), interpolation=cv2.INTER_CUBIC)
        denoised = cv2.fastNlMeansDenoising(upscaled, None, h=25, templateWindowSize=7, searchWindowSize=31)
        clahe = cv2.createCLAHE(clipLimit=6.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(denoised)
        _, binary = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return binary
    
    def extract_invoice_info(self, top_right_image):
        pil_image = Image.fromarray(top_right_image)
        text = pytesseract.image_to_string(pil_image, config='--oem 3 --psm 6', lang='eng')
        text2 = pytesseract.image_to_string(pil_image, config='--oem 3 --psm 11', lang='eng')
        combined_text = text + "\n" + text2
        
        invoice_nr = "N/A"
        invoice_date = "N/A"
        
        patterns_nr = [
            r'INVOICE\s+NR\s*[:\-]?\s*([A-Z]{2}-\d{3}-\d{6})',
            r'\b([A-Z]{2}-\d{3}-\d{6})\b',
        ]
        
        for pattern in patterns_nr:
            match = re.search(pattern, combined_text, re.IGNORECASE)
            if match:
                invoice_nr = match.group(1).strip()
                if '-' not in invoice_nr and len(invoice_nr) == 11:
                    invoice_nr = f"{invoice_nr[:2]}-{invoice_nr[2:5]}-{invoice_nr[5:]}"
                break
        
        patterns_date = [
            r'INVOICE\s+DATE\s*[:\-]?\s*(\d{2}[-/]\s*[A-Z]{3}[-/]\s*\d{2})',
            r'\b(\d{2}[-/\s]*[A-Z]{3}[-/\s]*\d{2})\b',
        ]
        
        for pattern in patterns_date:
            match = re.search(pattern, combined_text, re.IGNORECASE)
            if match:
                invoice_date = re.sub(r'[/\s]+', '-', match.group(1).strip())
                break
        
        return invoice_nr, invoice_date
    
    def _extract_airline(self, text):
        match = re.search(r'AIRLINE\s*:\s*(\d{2,3})', text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
        match = re.search(r'AIRLINE[^\d]*(\d{2,3})', text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
        return "N/A"
    
    def _extract_fournisseur(self, text):
        airlines = ['Royal Air Maroc', 'Air France', 'Emirates', 'Turkish Airlines', 'Lufthansa', 'Qatar Airways']
        for airline in airlines:
            if re.search(re.escape(airline).replace(r'\ ', r'\s+'), text, re.IGNORECASE):
                return airline
        return "N/A"
    
    def extract_data_lines(self, image):
        pil_image = Image.fromarray(image)
        data = pytesseract.image_to_data(pil_image, config='--oem 3 --psm 6', lang='eng', output_type=pytesseract.Output.DICT)
        
        data_start_y = int(image.shape[0] * 0.20)
        lines_dict = {}
        tolerance_y = 20
        
        for i, text in enumerate(data['text']):
            if data['conf'][i] > 0 and text.strip():
                y = data['top'][i]
                if y < data_start_y:
                    continue
                
                x = data['left'][i]
                line_y = None
                
                for existing_y in lines_dict.keys():
                    if abs(y - existing_y) < tolerance_y:
                        line_y = existing_y
                        break
                
                if line_y is None:
                    line_y = y
                    lines_dict[line_y] = []
                
                lines_dict[line_y].append({'text': text.strip(), 'x': x})
        
        for y in lines_dict:
            lines_dict[y] = sorted(lines_dict[y], key=lambda item: item['x'])
        
        return lines_dict
    
    def parse_data_line_sequential(self, line_items: list) -> dict:
        if not line_items or len(line_items) < 5:
            return None
        
        full_line = ' '.join([item['text'] for item in line_items])
        
        skip_patterns = [r'^\s*IATA', r'^\s*AGENT', r'^\s*TOTAL', r'^\s*GRAND', r'^\s*INVOICE']
        for pattern in skip_patterns:
            if re.search(pattern, full_line, re.IGNORECASE):
                return None
        
        awb = None
        for item in line_items[:5]:
            if re.match(r'^\d{8}$', item['text']):
                awb = item['text']
                break
        
        if not awb:
            return None
        
        sp_orgdes = None
        for item in line_items[:8]:
            if re.match(r'^[A-Z]{5,9}$', item['text'].upper()):
                sp_orgdes = item['text'].upper()
                break
        
        if not sp_orgdes:
            return None
        
        all_numbers = [item['text'] for item in line_items if re.match(r'^-?\d+\.?\d*$', item['text']) and item['text'] != awb]
        
        if len(all_numbers) < 11:
            return None
        
        return {
            'AWB_SERIAL': awb,
            'SP_ORGDES': sp_orgdes,
            'WEIGHT': all_numbers[0],
            'PREPAID_CHARGES_WEIGHT_VALUATION_CHARGES': all_numbers[1],
            'PREPAID_CHARGES_OTHER_CHARGES_DUE_AIRL': all_numbers[2],
            'COLLECT_CHARGES_WEIGHT_VALUATION_CHARGES': all_numbers[3],
            'COLLECT_CHARGES_OTHER_DUE_AGENT': all_numbers[4],
            'COMMISSION': all_numbers[5],
            'INCENTIVE': all_numbers[6],
            'NET_AMOUNT_BEFORE_TAX': all_numbers[7],
            'Tax': all_numbers[8],
            'NET_AMOUNT_PAYABLE': all_numbers[9],
            'EXEC_DATE_AWB': all_numbers[10]
        }
    
    def clean_number(self, value: str) -> float:
        if not value:
            return 0.0
        cleaned = re.sub(r'[^0-9.\-]', '', str(value)).strip()
        try:
            return round(float(cleaned), 2) if cleaned else 0.0
        except:
            return 0.0
    
    def extract(self, callback=None) -> pd.DataFrame:
        if callback:
            callback(f"Traitement {Path(self.image_path).name}...", None)
        
        enhanced = self.enhance_image()
        header_image = self.extract_header_region()
        
        text = pytesseract.image_to_string(Image.fromarray(enhanced), lang='eng')
        
        top_right_image = self.extract_top_right_region()
        invoice_nr, invoice_date = self.extract_invoice_info(top_right_image)
        
        header_text = pytesseract.image_to_string(Image.fromarray(header_image), lang='eng')
        
        combined_text = header_text + "\n" + text
        airline = self._extract_airline(combined_text)
        fournisseur = self._extract_fournisseur(combined_text)
        
        lines_dict = self.extract_data_lines(enhanced)
        data_rows = []
        
        for y in sorted(lines_dict.keys()):
            parsed = self.parse_data_line_sequential(lines_dict[y])
            if parsed:
                parsed.update({
                    'PDF': self.pdf_origin,
                    'AIRLINE': airline,
                    'FOURNISSEUR': fournisseur,
                    'INVOICE_NR': invoice_nr,
                    'INVOICE_DATE': invoice_date
                })
                data_rows.append(parsed)
        
        if not data_rows:
            return pd.DataFrame()
        
        df = pd.DataFrame(data_rows)
        
        numeric_cols = ['WEIGHT', 'COMMISSION', 'NET_AMOUNT_BEFORE_TAX', 'Tax', 'NET_AMOUNT_PAYABLE']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = df[col].apply(self.clean_number)
        
        df.insert(1, 'N° Docket', df['AIRLINE'] + '-' + df['AWB_SERIAL'])
        
        return df

def transform_to_accounting_format(df_iata: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        'Company code': df_iata['AIRLINE'],
        'LTA': df_iata['N° Docket'],
        'Product': '',
        'INVOICE NB': df_iata['INVOICE_NR'],
        'INVOICE DATE': df_iata['INVOICE_DATE'],
        'SUPLIER': df_iata['FOURNISSEUR'],
        'Quantity': 1,
        'PRICE HT': df_iata['NET_AMOUNT_BEFORE_TAX'],
        'TVA': 0,
        'PRICE TTC': df_iata['NET_AMOUNT_BEFORE_TAX']
    })

# ============================================================================= 
# ROUTES API
# ============================================================================= 

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/health')
def health_check():
    return jsonify({
        'status': 'ok',
        'tesseract': TESSERACT_OK,
        'message': TESSERACT_MSG
    })

@app.route('/api/upload', methods=['POST'])
def upload_files():
    try:
        if 'files[]' not in request.files:
            return jsonify({'error': 'Aucun fichier'}), 400
        
        files = request.files.getlist('files[]')
        
        session_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        session_folder = app.config['UPLOAD_FOLDER'] / session_id
        session_folder.mkdir(parents=True, exist_ok=True)
        
        uploaded_files = []
        
        for file in files:
            if file and file.filename.endswith('.pdf'):
                filename = secure_filename(file.filename)
                filepath = session_folder / filename
                file.save(filepath)
                
                converter = PDFToImageConverter(str(filepath), str(session_folder))
                page_count = converter.get_page_count()
                
                uploaded_files.append({
                    'filename': filename,
                    'path': str(filepath),
                    'pages': page_count
                })
        
        sessions[session_id] = {
            'files': uploaded_files,
            'folder': str(session_folder),
            'created': datetime.now().isoformat()
        }
        
        return jsonify({
            'success': True,
            'session_id': session_id,
            'files': uploaded_files
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def update_progress(session_id, message, progress):
    """Mise à jour du progrès"""
    if session_id in processing_status:
        processing_status[session_id]['message'] = message
        processing_status[session_id]['progress'] = progress
        processing_status[session_id]['logs'].append(f"[{datetime.now().strftime('%H:%M:%S')}] {message}")

@app.route('/api/process', methods=['POST'])
def process_extraction():
    try:
        data = request.json
        session_id = data.get('session_id')
        files_data = data.get('files', [])
        dpi = data.get('dpi', 200)
        
        if not session_id or session_id not in sessions:
            return jsonify({'error': 'Session invalide'}), 400
        
        # Initialiser le statut
        processing_status[session_id] = {
            'status': 'processing',
            'progress': 0,
            'message': 'Initialisation...',
            'logs': []
        }
        
        # Lancer le traitement dans un thread
        thread = threading.Thread(
            target=run_extraction_process,
            args=(session_id, files_data, dpi)
        )
        thread.start()
        
        return jsonify({'success': True, 'session_id': session_id})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def run_extraction_process(session_id, files_data, dpi):
    """Processus d'extraction complet"""
    try:
        session = sessions[session_id]
        session_folder = Path(session['folder'])
        images_folder = session_folder / 'images'
        images_folder.mkdir(exist_ok=True)
        
        update_progress(session_id, '🚀 Démarrage de l\'extraction...', 0)
        
        # Conversion PDF → Images
        all_image_paths = []
        total_pages = sum(len(f['pages']) for f in files_data)
        processed_pages = 0
        
        for file_data in files_data:
            pdf_path = file_data['path']
            pages = file_data['pages']
            
            update_progress(session_id, f"📄 Conversion {Path(pdf_path).name}...", 10 + (processed_pages / total_pages * 30))
            
            converter = PDFToImageConverter(pdf_path, str(images_folder), dpi)
            
            def page_callback(msg, prog):
                update_progress(session_id, msg, 10 + prog)
            
            image_paths = converter.convert_pages(pages, page_callback)
            all_image_paths.extend(image_paths)
            processed_pages += len(pages)
        
        update_progress(session_id, f'✅ {len(all_image_paths)} images créées', 40)
        
        # Extraction IATA
        all_dfs = []
        
        for i, img_path in enumerate(all_image_paths):
            try:
                progress = 40 + (i / len(all_image_paths) * 50)
                
                def extract_callback(msg, prog):
                    update_progress(session_id, msg, progress)
                
                extractor = IATAExtractorComplete(img_path)
                df = extractor.extract(extract_callback)
                
                if not df.empty:
                    all_dfs.append(df)
                    update_progress(session_id, f'✅ {Path(img_path).name}: {len(df)} lignes', progress)
                else:
                    update_progress(session_id, f'⚠️ {Path(img_path).name}: Aucune donnée', progress)
                    
            except Exception as e:
                update_progress(session_id, f'❌ Erreur {Path(img_path).name}: {str(e)}', progress)
        
        if not all_dfs:
            processing_status[session_id]['status'] = 'error'
            processing_status[session_id]['error'] = 'Aucune donnée extraite'
            return
        
        # Fusion et export
        update_progress(session_id, '💾 Génération des fichiers Excel...', 90)
        
        df_iata = pd.concat(all_dfs, ignore_index=True)
        df_accounting = transform_to_accounting_format(df_iata)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        file1 = session_folder / f"1_IATA_Extraction_{timestamp}.xlsx"
        file2 = session_folder / f"2_Format_Comptabilite_{timestamp}.xlsx"
        
        df_iata.to_excel(file1, index=False, engine='openpyxl')
        df_accounting.to_excel(file2, index=False, engine='openpyxl')
        
        # Statistiques
        stats = {
            'total_lines': len(df_iata),
            'airlines': list(df_iata['AIRLINE'].unique()),
            'suppliers': list(df_iata['FOURNISSEUR'].unique()),
            'total_weight': float(df_iata['WEIGHT'].sum()) if 'WEIGHT' in df_iata.columns else 0,
            'total_amount': float(df_iata['NET_AMOUNT_PAYABLE'].sum()) if 'NET_AMOUNT_PAYABLE' in df_iata.columns else 0,
            'pdfs': list(df_iata['PDF'].unique()) if 'PDF' in df_iata.columns else []
        }
        
        # Sauvegarder les previews
        preview_iata = df_iata.head(20).to_dict('records')
        preview_accounting = df_accounting.head(20).to_dict('records')
        
        processing_status[session_id].update({
            'status': 'completed',
            'progress': 100,
            'message': '🎉 Extraction terminée!',
            'file1': file1.name,
            'file2': file2.name,
            'stats': stats,
            'preview_iata': preview_iata,
            'preview_accounting': preview_accounting,
            'images': [Path(p).name for p in all_image_paths]
        })
        
    except Exception as e:
        import traceback
        processing_status[session_id]['status'] = 'error'
        processing_status[session_id]['error'] = str(e)
        processing_status[session_id]['traceback'] = traceback.format_exc()

@app.route('/api/status/<session_id>')
def get_status(session_id):
    """Récupérer le statut du traitement"""
    if session_id not in processing_status:
        return jsonify({'error': 'Session non trouvée'}), 404
    
    return jsonify(processing_status[session_id])

@app.route('/api/download/<session_id>/<filename>')
def download_file(session_id, filename):
    try:
        if session_id not in sessions:
            return jsonify({'error': 'Session non trouvée'}), 404
        
        file_path = Path(sessions[session_id]['folder']) / filename
        
        if not file_path.exists():
            return jsonify({'error': 'Fichier non trouvé'}), 404
        
        return send_file(file_path, as_attachment=True)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/view-image/<session_id>/<filename>')
def view_image(session_id, filename):
    """Visualiser une image générée"""
    try:
        if session_id not in sessions:
            return jsonify({'error': 'Session non trouvée'}), 404
        
        images_folder = Path(sessions[session_id]['folder']) / 'images'
        image_path = images_folder / filename
        
        if not image_path.exists():
            return jsonify({'error': 'Image non trouvée'}), 404
        
        return send_file(image_path, mimetype='image/png')
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/cleanup/<session_id>', methods=['DELETE'])
def cleanup_session(session_id):
    try:
        if session_id in sessions:
            folder = Path(sessions[session_id]['folder'])
            if folder.exists():
                shutil.rmtree(folder)
            del sessions[session_id]
        
        if session_id in processing_status:
            del processing_status[session_id]
        
        return jsonify({'success': True})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    print("="*60)
    print("🚀 IATA Extractor - Professional Web Server")
    print("="*60)
    print(f"Status: {TESSERACT_MSG}")
    print("Server: http://localhost:5000")
    print("="*60)
    
    app.run(debug=True, host='0.0.0.0', port=5000, threaded=True)