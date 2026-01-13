#!/usr/bin/env python
# coding: utf-8

"""
Pipeline Complet: PDF → Images → Extraction IATA → Excel
Combine la conversion PDF et l'extraction OCR en un seul script
VERSION FINALE AVEC COLONNE PDF ORIGIN + AUTO-CONFIGURATION TESSERACT
"""

import os
import sys
from pathlib import Path
from datetime import datetime
import warnings
import platform

# Imports pour PDF
import fitz  # PyMuPDF

# Imports pour OCR
import cv2
import numpy as np
import pytesseract
from PIL import Image
import pandas as pd
import re

warnings.filterwarnings('ignore')

# ============================================================================= 
# CONFIGURATION AUTOMATIQUE DE TESSERACT
# ============================================================================= 

def configure_tesseract():
    """Configure automatiquement le chemin de Tesseract selon l'OS"""
    
    # Chemins possibles pour Windows
    possible_paths_windows = [
        r'C:\Program Files\Tesseract-OCR\tesseract.exe',
        r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
        r'C:\Tesseract-OCR\tesseract.exe',
        r'C:\Users\Public\Tesseract-OCR\tesseract.exe'
    ]
    
    # Chemins possibles pour Linux/Mac
    possible_paths_unix = [
        '/usr/bin/tesseract',
        '/usr/local/bin/tesseract',
        '/opt/homebrew/bin/tesseract'
    ]
    
    system = platform.system()
    
    if system == 'Windows':
        paths_to_check = possible_paths_windows
    else:
        paths_to_check = possible_paths_unix
    
    # Vérifier si Tesseract est déjà accessible
    try:
        pytesseract.get_tesseract_version()
        print("✅ Tesseract OCR trouvé et configuré automatiquement")
        return True
    except:
        pass
    
    # Chercher Tesseract dans les chemins possibles
    for path in paths_to_check:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            try:
                pytesseract.get_tesseract_version()
                print(f"✅ Tesseract OCR trouvé: {path}")
                return True
            except:
                continue
    
    # Tesseract non trouvé
    print("\n" + "="*80)
    print("❌ ERREUR: Tesseract OCR n'est pas installé")
    print("="*80)
    print("\n📥 INSTALLATION REQUISE:")
    
    if system == 'Windows':
        print("\n1. Téléchargez Tesseract pour Windows:")
        print("   https://github.com/UB-Mannheim/tesseract/wiki")
        print("\n2. Installez le fichier .exe téléchargé")
        print("\n3. Pendant l'installation, notez le chemin (ex: C:\\Program Files\\Tesseract-OCR)")
        print("\n4. Relancez ce script")
    elif system == 'Darwin':  # macOS
        print("\nInstallez via Homebrew:")
        print("   brew install tesseract")
    else:  # Linux
        print("\nInstallez via votre gestionnaire de paquets:")
        print("   Ubuntu/Debian: sudo apt-get install tesseract-ocr")
        print("   Fedora: sudo dnf install tesseract")
        print("   Arch: sudo pacman -S tesseract")
    
    print("\n" + "="*80 + "\n")
    return False

# Vérifier Tesseract au démarrage
if not configure_tesseract():
    print("❌ Impossible de continuer sans Tesseract OCR")
    input("\nAppuyez sur Entrée pour quitter...")
    sys.exit(1)

# ============================================================================= 
# PARTIE 1: CONVERSION PDF VERS IMAGES
# ============================================================================= 

class PDFToImageConverter:
    """Convertit les pages sélectionnées de PDFs en images"""
    
    def __init__(self, pdf_folder: str, output_folder: str = None, dpi: int = 200):
        self.pdf_folder = Path(pdf_folder)
        self.output_folder = Path(output_folder) if output_folder else self.pdf_folder / "images_extraites"
        self.dpi = dpi
        self.zoom = dpi / 72
        
    def get_page_numbers(self, pdf_name: str, total_pages: int) -> list:
        """Demande à l'utilisateur quelles pages extraire avec validation robuste"""
        print(f"\n📄 PDF: {pdf_name}")
        print(f"   Nombre total de pages: {total_pages}")
        print("   Entrez les pages à extraire (exemples: 1,3,5 ou 1-5 ou 'all' pour toutes)")
        print("   Tapez 'skip' pour passer ce PDF")
        
        max_attempts = 5
        attempt = 0
        
        while attempt < max_attempts:
            attempt += 1
            user_input = input("   Pages: ").strip().lower()
            
            # Option pour passer le PDF
            if user_input == 'skip':
                print("   ⏭️ PDF ignoré")
                return []
            
            # Toutes les pages
            if user_input == 'all':
                return list(range(1, total_pages + 1))
            
            # Validation de l'entrée
            if not user_input:
                print("   ⚠️ Erreur: Entrée vide. Veuillez entrer des numéros de pages.")
                continue
            
            try:
                pages = []
                parts = user_input.split(',')
                invalid_pages = []
                
                for part in parts:
                    part = part.strip()
                    
                    # Gestion des plages (ex: 1-5)
                    if '-' in part:
                        try:
                            start, end = part.split('-')
                            start = int(start.strip())
                            end = int(end.strip())
                            
                            # Validation de la plage
                            if start < 1 or end > total_pages:
                                invalid_pages.extend([p for p in range(start, end + 1) 
                                                    if p < 1 or p > total_pages])
                            elif start > end:
                                print(f"   ⚠️ Erreur: Plage invalide {start}-{end} (début > fin)")
                                continue
                            else:
                                pages.extend(range(start, end + 1))
                        except ValueError:
                            print(f"   ⚠️ Erreur: Format de plage invalide '{part}'. Utilisez le format: 1-5")
                            break
                    
                    # Gestion des pages individuelles
                    else:
                        try:
                            page_num = int(part)
                            if page_num < 1 or page_num > total_pages:
                                invalid_pages.append(page_num)
                            else:
                                pages.append(page_num)
                        except ValueError:
                            print(f"   ⚠️ Erreur: '{part}' n'est pas un numéro valide")
                            break
                
                # Si des pages invalides ont été trouvées
                if invalid_pages:
                    print(f"   ⚠️ Erreur: Les pages suivantes sont hors limites: {invalid_pages}")
                    print(f"   ℹ️ Les pages doivent être entre 1 et {total_pages}")
                    
                    # Proposer d'ignorer les pages invalides ou de réessayer
                    if pages:
                        valid_pages_str = ', '.join(map(str, sorted(set(pages))))
                        response = input(f"   Voulez-vous continuer avec seulement les pages valides ({valid_pages_str})? (O/n): ").strip().lower()
                        if response in ['o', 'oui', '']:
                            return sorted(set(pages))
                    continue
                
                # Si aucune page valide n'a été trouvée
                if not pages:
                    print("   ⚠️ Erreur: Aucune page valide trouvée")
                    continue
                
                # Succès
                return sorted(set(pages))
                
            except Exception as e:
                print(f"   ⚠️ Erreur inattendue: {e}")
                print("   ℹ️ Format attendu: 1,3,5 ou 1-5 ou 'all'")
        
        # Si on atteint le nombre maximum de tentatives
        print(f"   ❌ Nombre maximum de tentatives atteint ({max_attempts})")
        print("   ⏭️ Ce PDF sera ignoré")
        return []
    
    def convert(self) -> int:
        """Convertit les PDFs en images et retourne le nombre d'images créées"""
        self.output_folder.mkdir(parents=True, exist_ok=True)
        
        pdf_files = sorted(self.pdf_folder.glob('*.pdf'))
        
        if not pdf_files:
            print(f"❌ Aucun fichier PDF trouvé dans {self.pdf_folder}")
            return 0
        
        print(f"\n✅ {len(pdf_files)} PDF(s) trouvé(s)")
        print("=" * 60)
        
        total_images = 0
        processed_pdfs = 0
        skipped_pdfs = 0
        
        for pdf_path in pdf_files:
            try:
                pdf_name = pdf_path.stem
                doc = fitz.open(pdf_path)
                total_pages = len(doc)
                
                pages_to_extract = self.get_page_numbers(pdf_name, total_pages)
                
                # Si l'utilisateur a choisi de passer ce PDF
                if not pages_to_extract:
                    print(f"   ⏭️ PDF ignoré\n")
                    skipped_pdfs += 1
                    doc.close()
                    continue
                
                print(f"   🔄 Conversion en cours de {len(pages_to_extract)} page(s)...")
                
                for page_num in pages_to_extract:
                    try:
                        page = doc[page_num - 1]
                        mat = fitz.Matrix(self.zoom, self.zoom)
                        pix = page.get_pixmap(matrix=mat)
                        
                        image_name = f"{pdf_name}_page{page_num}.png"
                        image_path = self.output_folder / image_name
                        
                        pix.save(image_path)
                        print(f"   ✅ {image_name} créée")
                        total_images += 1
                        
                    except Exception as e:
                        print(f"   ❌ Erreur lors de la conversion de la page {page_num}: {str(e)}")
                
                doc.close()
                processed_pdfs += 1
                print(f"   ✅ {len(pages_to_extract)} page(s) convertie(s) pour {pdf_name}\n")
                
            except Exception as e:
                print(f"   ❌ Erreur avec {pdf_path.name}: {str(e)}\n")
        
        print("=" * 60)
        print(f"🎉 Conversion PDF terminée!")
        print(f"📊 PDFs traités: {processed_pdfs}/{len(pdf_files)}")
        if skipped_pdfs > 0:
            print(f"⏭️ PDFs ignorés: {skipped_pdfs}")
        print(f"📊 Total: {total_images} image(s) créée(s)")
        print(f"📁 Dossier de sortie: {self.output_folder.absolute()}")
        
        return total_images

# ============================================================================= 
# PARTIE 2: EXTRACTION IATA DEPUIS IMAGES
# ============================================================================= 

class IATAExtractorComplete:
    """Extracteur IATA avec génération de 2 fichiers Excel"""
    
    def __init__(self, image_path: str):
        self.image_path = image_path
        self.airline = None
        self.fournisseur = None
        self.invoice_nr = None
        self.invoice_date = None
        # Extraire le nom du fichier source (nom du PDF + page)
        self.pdf_origin = Path(image_path).stem
    
    def enhance_image(self):
        """Amélioration image pour OCR optimal"""
        image = cv2.imread(self.image_path)
        if image is None:
            raise ValueError(f"❌ Impossible de charger: {self.image_path}")
        
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        
        scale = 4.0
        width = int(gray.shape[1] * scale)
        height = int(gray.shape[0] * scale)
        upscaled = cv2.resize(gray, (width, height), interpolation=cv2.INTER_CUBIC)
        
        denoised = cv2.fastNlMeansDenoising(upscaled, None, h=15, 
                                           templateWindowSize=7, searchWindowSize=25)
        
        clahe = cv2.createCLAHE(clipLimit=4.0, tileGridSize=(16, 16))
        enhanced = clahe.apply(denoised)
        
        normalized = cv2.normalize(enhanced, None, 0, 255, cv2.NORM_MINMAX)
        
        _, binary = cv2.threshold(normalized, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        return binary
    
    def extract_header_region(self):
        """Extrait la région d'en-tête"""
        image = cv2.imread(self.image_path)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        height = gray.shape[0]
        
        header = gray[0:int(height * 0.25), :]
        
        scale = 5.0
        width = int(header.shape[1] * scale)
        h = int(header.shape[0] * scale)
        upscaled = cv2.resize(header, (width, h), interpolation=cv2.INTER_CUBIC)
        
        denoised = cv2.fastNlMeansDenoising(upscaled, None, h=20, 
                                           templateWindowSize=7, searchWindowSize=31)
        
        clahe = cv2.createCLAHE(clipLimit=5.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(denoised)
        
        _, binary = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        return binary
    
    def extract_top_right_region(self):
        """Extrait la région en haut à droite pour Invoice NR et Date"""
        image = cv2.imread(self.image_path)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        height, width = gray.shape
        
        top_right = gray[0:int(height * 0.25), int(width * 0.40):]
        
        scale = 6.0
        w = int(top_right.shape[1] * scale)
        h = int(top_right.shape[0] * scale)
        upscaled = cv2.resize(top_right, (w, h), interpolation=cv2.INTER_CUBIC)
        
        denoised = cv2.fastNlMeansDenoising(upscaled, None, h=25, 
                                           templateWindowSize=7, searchWindowSize=31)
        
        clahe = cv2.createCLAHE(clipLimit=6.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(denoised)
        
        _, binary = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        return binary
    
    def extract_invoice_info(self, top_right_image):
        """Extrait Invoice NR et Invoice Date"""
        config = '--oem 3 --psm 6'
        pil_image = Image.fromarray(top_right_image)
        text = pytesseract.image_to_string(pil_image, config=config, lang='eng')
        
        config2 = '--oem 3 --psm 11'
        text2 = pytesseract.image_to_string(pil_image, config=config2, lang='eng')
        
        combined_text = text + "\n" + text2
        
        invoice_nr = "N/A"
        invoice_date = "N/A"
        
        patterns_nr = [
            r'INVOICE\s+NR\s*[:\-]?\s*([A-Z]{2}-\d{3}-\d{6})',
            r'INVOICE\s+NR\s*[:\-]?\s*([A-Z]{2}\d{3}\d{6})',
            r'NR\s*[:\-]?\s*([A-Z]{2}-\d{3}-\d{6})',
            r'NR\s*[:\-]?\s*([A-Z]{2}\d{3}\d{6})',
            r'\b([A-Z]{2}-\d{3}-\d{6})\b',
            r'\b([A-Z]{2}\d{3}\d{6})\b',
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
            r'DATE\s*[:\-]?\s*(\d{2}[-/]\s*[A-Z]{3}[-/]\s*\d{2})',
            r'\b(\d{2}[-/]\s*[A-Z]{3}[-/]\s*\d{2})\b',
            r'INVOICE\s+DATE\s*[:\-]?\s*(\d{2}\s*[A-Z]{3}\s*\d{2})',
            r'DATE\s*[:\-]?\s*(\d{2}\s*[A-Z]{3}\s*\d{2})',
            r'\b(\d{2}\s*[A-Z]{3}\s*\d{2})\b',
        ]
        
        for pattern in patterns_date:
            match = re.search(pattern, combined_text, re.IGNORECASE)
            if match:
                date_str = match.group(1).strip()
                date_str = re.sub(r'[/\s]+', '-', date_str)
                invoice_date = date_str
                break
        
        if invoice_date == "N/A":
            month_pattern = r'\b(\d{2})[-/\s]*(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[-/\s]*(\d{2})\b'
            match = re.search(month_pattern, combined_text, re.IGNORECASE)
            if match:
                day = match.group(1)
                month = match.group(2).upper()
                year = match.group(3)
                invoice_date = f"{day}-{month}-{year}"
        
        return invoice_nr, invoice_date
    
    def extract_invoice_from_full_text(self, full_text):
        """Extraction de secours depuis tout le texte OCR"""
        invoice_nr = "N/A"
        invoice_date = "N/A"
        
        patterns_nr = [
            r'INVOICE\s+NR\s*[:\-]?\s*([A-Z]{2}-\d{3}-\d{6})',
            r'NR\s*[:\-]?\s*([A-Z]{2}-\d{3}-\d{6})',
            r'\b([A-Z]{2}-\d{3}-\d{6})\b',
            r'INVOICE\s+NR\s*[:\-]?\s*([A-Z]{2}\d{11})',
        ]
        
        for pattern in patterns_nr:
            match = re.search(pattern, full_text, re.IGNORECASE)
            if match:
                invoice_nr = match.group(1).strip()
                if '-' not in invoice_nr and len(invoice_nr) == 11:
                    invoice_nr = f"{invoice_nr[:2]}-{invoice_nr[2:5]}-{invoice_nr[5:]}"
                break
        
        month_pattern = r'\b(\d{2})[-/\s]*(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[-/\s]*(\d{2})\b'
        matches = re.finditer(month_pattern, full_text, re.IGNORECASE)
        for match in matches:
            day = match.group(1)
            month = match.group(2).upper()
            year = match.group(3)
            invoice_date = f"{day}-{month}-{year}"
            break
        
        return invoice_nr, invoice_date
    
    def extract_airline_and_supplier(self, header_image, full_text):
        """Extraction robuste de l'Airline et du Fournisseur"""
        config_header = '--oem 3 --psm 6 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ:- '
        pil_header = Image.fromarray(header_image)
        header_text = pytesseract.image_to_string(pil_header, config=config_header, lang='eng')
        
        combined_text = header_text + "\n" + full_text
        
        airline = self._extract_airline(combined_text)
        fournisseur = self._extract_fournisseur(combined_text)
        
        return airline, fournisseur
    
    def _extract_airline(self, text):
        """Extrait le code Airline"""
        pattern1 = r'AIRLINE\s*:\s*(\d{2,3})'
        match = re.search(pattern1, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
        
        pattern2 = r'AIRLINE[^\d]*(\d{2,3})'
        match = re.search(pattern2, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
        
        lines = text.split('\n')[:10]
        for line in lines:
            if 'AIRLINE' in line.upper():
                numbers = re.findall(r'\b(\d{2,3})\b', line)
                if numbers:
                    valid = [n for n in numbers if n != '00' and len(n) >= 2]
                    if valid:
                        return valid[0]
        
        return "N/A"
    
    def _extract_fournisseur(self, text):
        """Extrait le nom du fournisseur"""
        text = text.replace('Roval', 'Royal')
        text = text.replace('Rir', 'Air')
        text = text.replace('Marcc', 'Maroc')
        text = text.replace('Naroc', 'Maroc')
        
        pattern1 = r'(Royal\s+Air\s+\w+)'
        match = re.search(pattern1, text, re.IGNORECASE)
        if match:
            name = match.group(1).strip()
            name = re.sub(r'\s+', ' ', name)
            return name.title()
        
        airlines_db = [
            'Royal Air Maroc', 'Air France', 'Emirates', 'Turkish Airlines',
            'Lufthansa', 'Qatar Airways', 'Etihad', 'Air Arabia', 'RAM',
            'TAP Air Portugal', 'Iberia', 'British Airways'
        ]
        
        for airline in airlines_db:
            pattern = re.escape(airline).replace(r'\ ', r'\s+')
            if re.search(pattern, text, re.IGNORECASE):
                return airline
        
        return "N/A"
    
    def extract_data_lines(self, image):
        """Extraction avec OCR puis organisation par ligne"""
        config = '--oem 3 --psm 6'
        pil_image = Image.fromarray(image)
        data = pytesseract.image_to_data(pil_image, config=config, lang='eng', 
                                        output_type=pytesseract.Output.DICT)
        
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
                
                lines_dict[line_y].append({
                    'text': text.strip(),
                    'x': x,
                    'y': y,
                    'conf': data['conf'][i]
                })
        
        for y in lines_dict:
            lines_dict[y] = sorted(lines_dict[y], key=lambda item: item['x'])
        
        return lines_dict
    
    def parse_data_line_sequential(self, line_items: list) -> dict:
        """Parse une ligne en extrayant les valeurs dans l'ordre exact"""
        if not line_items or len(line_items) < 5:
            return None
        
        full_line = ' '.join([item['text'] for item in line_items])
        
        skip_patterns = [
            r'^\s*IATA', r'^\s*AGENT', r'^\s*AWB\s+SP', r'^\s*SERIAL',
            r'^\s*NUMBER', r'^\s*CHARGES', r'^\s*INTERNATIONAL\s+CARGO',
            r'^\s*TOTAL', r'^\s*GRAND', r'^\s*===', r'^\s*---',
            r'^\s*INVOICE', r'^\s*VAT', r'^\s*BILLING', r'^\s*Morocco',
            r'^\s*AIRLINE', r'^\s*Royal', r'^\s*PREPAID', r'^\s*COLLECT',
            r'^\s*WEIGHT', r'^\s*COMMISSION', r'^\s*DOCKET',
            r'^\s*FOURNISSEUR', r'^\s*BROUGHT\s+FORWARD', r'^\s*CARGO'
        ]
        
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
        
        all_numbers = []
        for item in line_items:
            text = item['text']
            if re.match(r'^-?\d+\.?\d*$', text) and text != awb:
                all_numbers.append(text)
        
        if len(all_numbers) < 11:
            return None
        
        all_numbers = all_numbers[:11]
        
        data = {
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
        
        return data
    
    def clean_number(self, value: str) -> float:
        """Nettoie et convertit un nombre"""
        if not value or not str(value).strip():
            return 0.0
        
        cleaned = re.sub(r'[^0-9.\-]', '', str(value))
        cleaned = cleaned.strip()
        
        if not cleaned or cleaned in ['.', '-', '.-', '-.']:
            return 0.0
        
        if cleaned.count('.') > 1:
            parts = cleaned.split('.')
            cleaned = parts[0] + '.' + ''.join(parts[1:])
        
        try:
            val = float(cleaned)
            if abs(val) > 100000000:
                return 0.0
            return round(val, 2)
        except:
            return 0.0
    
    def extract(self) -> pd.DataFrame:
        """Pipeline complet avec extraction séquentielle"""
        print(f"📥 {Path(self.image_path).name}")
        
        enhanced = self.enhance_image()
        print(f"   ✓ Image: {enhanced.shape[1]}x{enhanced.shape[0]} px")
        
        header_image = self.extract_header_region()
        
        config = '--oem 3 --psm 6'
        pil_image = Image.fromarray(enhanced)
        text = pytesseract.image_to_string(pil_image, config=config, lang='eng')
        print(f"   ✓ OCR: {len(text)} car")
        
        top_right_image = self.extract_top_right_region()
        invoice_nr, invoice_date = self.extract_invoice_info(top_right_image)
        
        if invoice_nr == "N/A" or invoice_date == "N/A":
            print(f"   ⚠️ Fallback: recherche dans tout le texte")
            invoice_nr_fallback, invoice_date_fallback = self.extract_invoice_from_full_text(text)
            if invoice_nr == "N/A":
                invoice_nr = invoice_nr_fallback
            if invoice_date == "N/A":
                invoice_date = invoice_date_fallback
        
        self.invoice_nr = invoice_nr
        self.invoice_date = invoice_date
        print(f"   ✓ Invoice NR: {invoice_nr}")
        print(f"   ✓ Invoice Date: {invoice_date}")
        
        airline, fournisseur = self.extract_airline_and_supplier(header_image, text)
        self.airline = airline
        self.fournisseur = fournisseur
        print(f"   ✓ Airline: {airline}")
        print(f"   ✓ Fournisseur: {fournisseur}")
        
        lines_dict = self.extract_data_lines(enhanced)
        data_rows = []
        
        for y in sorted(lines_dict.keys()):
            line_items = lines_dict[y]
            parsed = self.parse_data_line_sequential(line_items)
            
            if parsed:
                parsed['AIRLINE'] = airline
                parsed['FOURNISSEUR'] = fournisseur
                parsed['INVOICE_NR'] = invoice_nr
                parsed['INVOICE_DATE'] = invoice_date
                parsed['PDF'] = self.pdf_origin  # AJOUT DE LA COLONNE PDF
                data_rows.append(parsed)
        
        print(f"   ✓ Lignes: {len(data_rows)}")
        
        if not data_rows:
            return pd.DataFrame()
        
        df = pd.DataFrame(data_rows)
        
        # Ordre des colonnes avec PDF en premier
        cols_order = [
            'PDF',  # NOUVELLE COLONNE EN PREMIÈRE POSITION
            'AIRLINE',
            'FOURNISSEUR',
            'INVOICE_NR',
            'INVOICE_DATE',
            'AWB_SERIAL',
            'SP_ORGDES',
            'WEIGHT',
            'PREPAID_CHARGES_WEIGHT_VALUATION_CHARGES',
            'PREPAID_CHARGES_OTHER_CHARGES_DUE_AIRL',
            'COLLECT_CHARGES_WEIGHT_VALUATION_CHARGES',
            'COLLECT_CHARGES_OTHER_DUE_AGENT',
            'COMMISSION',
            'INCENTIVE',
            'NET_AMOUNT_BEFORE_TAX',
            'Tax',
            'NET_AMOUNT_PAYABLE',
            'EXEC_DATE_AWB'
        ]
        
        cols_present = [col for col in cols_order if col in df.columns]
        df = df[cols_present]
        
        df['AWB_SERIAL'] = df['AWB_SERIAL'].apply(lambda x: re.sub(r'\D', '', str(x)))
        df = df[df['AWB_SERIAL'].str.len() == 8]
        
        df['SP_ORGDES'] = df['SP_ORGDES'].apply(lambda x: re.sub(r'[^A-Z]', '', str(x).upper()))
        
        numeric_cols = [
            'WEIGHT',
            'PREPAID_CHARGES_WEIGHT_VALUATION_CHARGES',
            'PREPAID_CHARGES_OTHER_CHARGES_DUE_AIRL',
            'COLLECT_CHARGES_WEIGHT_VALUATION_CHARGES',
            'COLLECT_CHARGES_OTHER_DUE_AGENT',
            'COMMISSION',
            'INCENTIVE',
            'NET_AMOUNT_BEFORE_TAX',
            'Tax',
            'NET_AMOUNT_PAYABLE'
        ]
        
        for col in numeric_cols:
            if col in df.columns:
                df[col] = df[col].apply(self.clean_number)
        
        df.insert(1, 'N° Docket', df['AIRLINE'] + '-' + df['AWB_SERIAL'])
        
        print(f"   ✅ Final: {len(df)} lignes\n")
        
        return df

def transform_to_accounting_format(df_iata: pd.DataFrame) -> pd.DataFrame:
    """Transforme le DataFrame IATA en format comptabilité"""
    df_accounting = pd.DataFrame()
    
    df_accounting['Company code'] = df_iata['AIRLINE']
    df_accounting['LTA'] = df_iata['N° Docket']
    df_accounting['Product'] = ''
    df_accounting['INVOICE NB'] = df_iata['INVOICE_NR']
    df_accounting['INVOICE DATE'] = df_iata['INVOICE_DATE']
    df_accounting['SUPLIER'] = df_iata['FOURNISSEUR']
    df_accounting['Quantity'] = 1
    df_accounting['PRICE HT'] = df_iata['NET_AMOUNT_BEFORE_TAX']
    df_accounting['TVA'] = 0
    df_accounting['PRICE TTC'] = df_iata['NET_AMOUNT_BEFORE_TAX']
    
    return df_accounting

def get_image_files(folder_path: str) -> list:
    """Récupère tous les fichiers image sans doublons"""
    supported_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif'}
    folder = Path(folder_path)
    
    if not folder.exists():
        raise ValueError(f"❌ Le dossier n'existe pas: {folder_path}")
    
    if not folder.is_dir():
        raise ValueError(f"❌ Le chemin n'est pas un dossier: {folder_path}")
    
    all_files = [f for f in folder.iterdir() if f.is_file()]
    
    image_files = []
    seen_paths = set()
    
    for file_path in all_files:
        if file_path.suffix.lower() in supported_extensions:
            abs_path = str(file_path.resolve())
            if abs_path not in seen_paths:
                seen_paths.add(abs_path)
                image_files.append(file_path)
    
    image_files = sorted(image_files)
    
    return [str(f) for f in image_files]

def process_images(images_folder: str, output_folder: str = None) -> tuple:
    """Traite toutes les images et génère 2 fichiers Excel"""
    image_files = get_image_files(images_folder)
    
    if not image_files:
        print(f"⚠️ Aucune image trouvée dans: {images_folder}")
        return pd.DataFrame(), pd.DataFrame()
    
    print("="*80)
    print(f"🎯 EXTRACTEUR IATA COMPLET - 2 FICHIERS EXCEL")
    print(f"   Extraction + Format Comptabilité")
    print("="*80)
    print(f"📁 Dossier: {images_folder}")
    print(f"📸 Images: {len(image_files)}")
    print("="*80 + "\n")
    
    all_dfs = []
    success_count = 0
    error_count = 0
    
    for i, img_path in enumerate(image_files, 1):
        print(f"[{i}/{len(image_files)}]")
        try:
            extractor = IATAExtractorComplete(img_path)
            df = extractor.extract()
            
            if not df.empty:
                all_dfs.append(df)
                success_count += 1
            else:
                print(f"⚠️ Aucune donnée\n")
                
        except Exception as e:
            print(f"❌ Erreur: {e}\n")
            error_count += 1
    
    if all_dfs:
        df_iata_complete = pd.concat(all_dfs, ignore_index=True)
        df_accounting = transform_to_accounting_format(df_iata_complete)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        if output_folder:
            output_folder_path = Path(output_folder)
        else:
            output_folder_path = Path(images_folder).parent
        
        output_folder_path.mkdir(parents=True, exist_ok=True)
        
        file1_iata = output_folder_path / f"1_IATA_Extraction_Complete_{timestamp}.xlsx"
        file2_accounting = output_folder_path / f"2_Format_Comptabilite_{timestamp}.xlsx"
        
        df_iata_complete.to_excel(file1_iata, index=False, engine='openpyxl')
        df_accounting.to_excel(file2_accounting, index=False, engine='openpyxl')
        
        print("="*80)
        print("📊 RÉSULTATS - 2 FICHIERS GÉNÉRÉS")
        print("="*80)
        print(f"\n📄 FICHIER 1 - EXTRACTION COMPLÈTE IATA:")
        print(f"   💾 {file1_iata}")
        print(f"   📊 {len(df_iata_complete)} lignes × {len(df_iata_complete.columns)} colonnes")
        print(f"\n📄 FICHIER 2 - FORMAT COMPTABILITÉ:")
        print(f"   💾 {file2_accounting}")
        print(f"   📊 {len(df_accounting)} lignes × {len(df_accounting.columns)} colonnes")
        print(f"\n✅ Succès: {success_count}/{len(image_files)}")
        print(f"❌ Erreurs: {error_count}/{len(image_files)}\n")
        
        print(f"✈️ Airlines: {df_iata_complete['AIRLINE'].unique()}")
        print(f"🏢 Fournisseurs: {df_iata_complete['FOURNISSEUR'].unique()}")
        print(f"📋 Invoice NRs: {df_iata_complete['INVOICE_NR'].unique()}")
        print(f"📑 PDFs traités: {df_iata_complete['PDF'].unique()}\n")
        
        if 'WEIGHT' in df_iata_complete.columns:
            print(f"⚖️ Poids total: {df_iata_complete['WEIGHT'].sum():,.2f} kg")
        
        if 'NET_AMOUNT_PAYABLE' in df_iata_complete.columns:
            print(f"💰 Montant total: {df_iata_complete['NET_AMOUNT_PAYABLE'].sum():,.2f} MAD")
        
        if 'Tax' in df_iata_complete.columns:
            tax_stats = df_iata_complete['Tax'].describe()
            print(f"\n📊 Statistiques Tax:")
            print(f"   Min: {tax_stats['min']:.2f}")
            print(f"   Max: {tax_stats['max']:.2f}")
            print(f"   Moyenne: {tax_stats['mean']:.2f}")
            
            if df_iata_complete['Tax'].max() > 0:
                print(f"   ⚠️ ALERTE: {len(df_iata_complete[df_iata_complete['Tax'] > 0])} lignes avec Tax > 0")
        
        print("\n" + "="*80)
        print("📋 APERÇU FICHIER 1 (EXTRACTION IATA COMPLÈTE)")
        print("="*80 + "\n")
        
        pd.set_option('display.max_columns', None)
        pd.set_option('display.width', 300)
        pd.set_option('display.float_format', '{:.2f}'.format)
        print(df_iata_complete.head(10).to_string(index=False))
        
        print("\n" + "="*80)
        print("📋 APERÇU FICHIER 2 (FORMAT COMPTABILITÉ)")
        print("="*80 + "\n")
        print(df_accounting.head(10).to_string(index=False))
        
        print("\n" + "="*80)
        print("✅ EXTRACTION TERMINÉE - 2 FICHIERS CRÉÉS")
        print("="*80 + "\n")
        
        return df_iata_complete, df_accounting
    
    else:
        print("\n❌ Aucune donnée extraite\n")
        return pd.DataFrame(), pd.DataFrame()

# ============================================================================= 
# PIPELINE PRINCIPAL
# ============================================================================= 

def main():
    """Pipeline complet: PDF → Images → Extraction IATA → Excel"""
    print("="*80)
    print("🚀 PIPELINE COMPLET: PDF → IMAGES → EXTRACTION IATA → EXCEL")
    print("="*80 + "\n")
    
    # Configuration des chemins
    pdf_folder = input("📂 Entrez le chemin du dossier contenant les PDFs: ").strip()
    
    if not os.path.exists(pdf_folder):
        print(f"❌ Le dossier '{pdf_folder}' n'existe pas!")
        return
    
    output_folder = input("📂 Entrez le chemin du dossier de sortie (ou appuyez sur Entrée pour utiliser le dossier des PDFs): ").strip()
    if not output_folder:
        output_folder = pdf_folder
    
    # Configuration DPI
    dpi_input = input("🎨 Résolution DPI pour les images [200]: ").strip()
    dpi = int(dpi_input) if dpi_input else 200
    
    print("\n" + "="*80)
    print("ÉTAPE 1/2: CONVERSION DES PDFs EN IMAGES")
    print("="*80 + "\n")
    
    # Étape 1: Conversion PDF → Images
    converter = PDFToImageConverter(pdf_folder, dpi=dpi)
    num_images = converter.convert()
    
    if num_images == 0:
        print("\n❌ Aucune image générée. Arrêt du pipeline.")
        return
    
    images_folder = converter.output_folder
    
    print("\n" + "="*80)
    print("ÉTAPE 2/2: EXTRACTION IATA DEPUIS LES IMAGES")
    print("="*80 + "\n")
    
    # Confirmation avant extraction
    response = input(f"Voulez-vous continuer avec l'extraction IATA des {num_images} images? (O/n): ").strip().lower()
    
    if response and response != 'o' and response != 'oui':
        print("\n⏸️ Pipeline arrêté par l'utilisateur.")
        return
    
    # Étape 2: Extraction IATA → Excel
    df_iata, df_accounting = process_images(str(images_folder), output_folder)
    
    if df_iata.empty:
        print("\n❌ Aucune donnée extraite des images.")
        return
    
    print("\n" + "="*80)
    print("🎉 PIPELINE TERMINÉ AVEC SUCCÈS!")
    print("="*80)
    print(f"\n📁 Dossier des images: {images_folder}")
    print(f"📁 Dossier de sortie: {output_folder}")
    print(f"\n✅ {num_images} images générées")
    print(f"✅ {len(df_iata)} lignes de données extraites")
    print(f"✅ 2 fichiers Excel créés")
    print(f"✅ Colonne PDF ajoutée pour traçabilité")
    print("\n" + "="*80)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️ Pipeline interrompu par l'utilisateur.")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Erreur fatale: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)