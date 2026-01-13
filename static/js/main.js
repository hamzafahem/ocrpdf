// ============================================================================= 
// CONFIGURATION ET VARIABLES GLOBALES
// ============================================================================= 

const API_BASE = '/api';
let currentSession = null;
let uploadedFiles = [];
let processingInterval = null;

// ============================================================================= 
// INITIALISATION
// ============================================================================= 

document.addEventListener('DOMContentLoaded', () => {
    console.log('🚀 IATA Extractor Professional Web App');

    checkServerHealth();
    setupEventListeners();
    setupTabSystem();
});

// ============================================================================= 
// VÉRIFICATION DU SERVEUR
// ============================================================================= 

async function checkServerHealth() {
    try {
        const response = await fetch(`${API_BASE}/health`);
        const data = await response.json();

        const statusBadge = document.getElementById('status-badge');

        if (data.status === 'ok' && data.tesseract) {
            statusBadge.innerHTML = `
                <div class="w-3 h-3 bg-green-400 rounded-full animate-pulse"></div>
                <span class="font-semibold">Serveur Opérationnel</span>
            `;
            statusBadge.className = 'bg-green-500/20 backdrop-blur-sm px-6 py-3 rounded-xl flex items-center gap-3';
        } else {
            statusBadge.innerHTML = `
                <div class="w-3 h-3 bg-yellow-400 rounded-full"></div>
                <span class="font-semibold">Tesseract Manquant</span>
            `;
            statusBadge.className = 'bg-yellow-500/20 backdrop-blur-sm px-6 py-3 rounded-xl flex items-center gap-3';

            showNotification('⚠️ Tesseract OCR non installé. Veuillez l\'installer.', 'warning', 5000);
        }
    } catch (error) {
        const statusBadge = document.getElementById('status-badge');
        statusBadge.innerHTML = `
            <div class="w-3 h-3 bg-red-400 rounded-full"></div>
            <span class="font-semibold">Erreur Serveur</span>
        `;
        statusBadge.className = 'bg-red-500/20 backdrop-blur-sm px-6 py-3 rounded-xl flex items-center gap-3';

        showNotification('❌ Impossible de se connecter au serveur', 'error');
    }
}

// ============================================================================= 
// ÉVÉNEMENTS
// ============================================================================= 

function setupEventListeners() {
    // Drop Zone
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');
    const browseBtn = document.getElementById('browse-btn');

    browseBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        fileInput.click();
    });

    dropZone.addEventListener('click', (e) => {
        if (e.target !== browseBtn) {
            fileInput.click();
        }
    });

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('border-primary', 'bg-primary/10');
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('border-primary', 'bg-primary/10');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('border-primary', 'bg-primary/10');

        const files = Array.from(e.dataTransfer.files).filter(f => f.name.endsWith('.pdf'));
        if (files.length > 0) {
            handleFileSelection(files);
        } else {
            showNotification('⚠️ Veuillez sélectionner des fichiers PDF', 'warning');
        }
    });

    fileInput.addEventListener('change', (e) => {
        const files = Array.from(e.target.files);
        if (files.length > 0) {
            handleFileSelection(files);
        }
    });

    // DPI Slider
    const dpiSlider = document.getElementById('dpi-slider');
    const dpiValue = document.getElementById('dpi-value');

    dpiSlider.addEventListener('input', (e) => {
        dpiValue.textContent = e.target.value;

        // Changement de couleur selon la valeur
        if (e.target.value <= 150) {
            dpiValue.className = 'text-5xl font-black text-green-500';
        } else if (e.target.value <= 250) {
            dpiValue.className = 'text-5xl font-black gradient-text';
        } else {
            dpiValue.className = 'text-5xl font-black text-red-500';
        }
    });

    // Buttons
    document.getElementById('start-extraction-btn').addEventListener('click', startExtraction);
    document.getElementById('reset-btn').addEventListener('click', resetApplication);
    document.getElementById('new-extraction-btn').addEventListener('click', resetApplication);
    document.getElementById('clear-logs-btn').addEventListener('click', clearLogs);
}

// ============================================================================= 
// GESTION DES FICHIERS
// ============================================================================= 

async function handleFileSelection(files) {
    if (files.length === 0) return;

    showNotification(`📤 Upload de ${files.length} fichier(s)...`, 'info');

    const formData = new FormData();
    files.forEach(file => {
        if (file.size > 200 * 1024 * 1024) {
            showNotification(`⚠️ ${file.name} dépasse 200MB`, 'warning');
            return;
        }
        formData.append('files[]', file);
    });

    try {
        const response = await fetch(`${API_BASE}/upload`, {
            method: 'POST',
            body: formData
        });

        const data = await response.json();

        if (data.success) {
            currentSession = data.session_id;
            uploadedFiles = data.files;

            displayUploadedFiles();
            showConfigurationSection();

            showNotification(`✅ ${data.files.length} fichier(s) uploadé(s)!`, 'success');

            // Scroll vers la configuration
            setTimeout(() => {
                document.getElementById('config-section').scrollIntoView({
                    behavior: 'smooth',
                    block: 'start'
                });
            }, 300);
        } else {
            throw new Error(data.error || 'Erreur upload');
        }
    } catch (error) {
        console.error('Upload error:', error);
        showNotification('❌ Erreur upload: ' + error.message, 'error');
    }
}

function displayUploadedFiles() {
    const filesList = document.getElementById('files-list');
    filesList.innerHTML = '';
    filesList.classList.remove('hidden');

    uploadedFiles.forEach((file, index) => {
        const fileCard = document.createElement('div');
        fileCard.className = 'flex items-center justify-between bg-gradient-to-r from-gray-50 to-gray-100 p-6 rounded-2xl border-2 border-gray-200 hover:border-primary transition-all duration-300 card';
        fileCard.innerHTML = `
            <div class="flex items-center gap-4 flex-1">
                <div class="bg-red-100 p-4 rounded-xl">
                    <i class="fas fa-file-pdf text-red-500 text-3xl"></i>
                </div>
                <div class="flex-1">
                    <p class="font-bold text-gray-800 text-lg">${file.filename}</p>
                    <p class="text-gray-500 mt-1">
                        <i class="fas fa-file-alt mr-2"></i>${file.pages} page(s)
                    </p>
                </div>
            </div>
            <button onclick="removeFile(${index})" class="bg-red-100 hover:bg-red-200 text-red-600 p-3 rounded-xl transition-all duration-300">
                <i class="fas fa-trash text-xl"></i>
            </button>
        `;
        filesList.appendChild(fileCard);
    });
}

function removeFile(index) {
    uploadedFiles.splice(index, 1);

    if (uploadedFiles.length === 0) {
        document.getElementById('files-list').classList.add('hidden');
        document.getElementById('config-section').classList.add('hidden');
        document.getElementById('file-input').value = '';
    } else {
        displayUploadedFiles();
        generatePDFConfiguration();
    }

    showNotification('🗑️ Fichier supprimé', 'info');
}

// ============================================================================= 
// CONFIGURATION
// ============================================================================= 

function showConfigurationSection() {
    document.getElementById('config-section').classList.remove('hidden');
    generatePDFConfiguration();
}

function generatePDFConfiguration() {
    const configList = document.getElementById('pdf-config-list');
    configList.innerHTML = '';

    uploadedFiles.forEach((file, index) => {
        const configCard = document.createElement('div');
        configCard.className = 'bg-gradient-to-br from-blue-50 to-indigo-50 rounded-2xl p-8 border-2 border-blue-200 card';
        configCard.innerHTML = `
            <div class="flex items-start gap-6">
                <div class="bg-gradient-to-br from-blue-500 to-indigo-600 p-5 rounded-2xl shadow-lg">
                    <i class="fas fa-file-pdf text-white text-4xl"></i>
                </div>
                <div class="flex-1">
                    <h3 class="font-bold text-2xl text-gray-800 mb-3">${file.filename}</h3>
                    <p class="text-gray-600 mb-6 flex items-center gap-2">
                        <i class="fas fa-layer-group"></i>
                        Total: <strong>${file.pages}</strong> page(s)
                    </p>
                    
                    <div class="space-y-4">
                        <div>
                            <label class="block text-sm font-bold text-gray-700 mb-3 flex items-center gap-2">
                                <i class="fas fa-tasks text-primary"></i>
                                Pages à extraire
                            </label>
                            <input 
                                type="text" 
                                id="pages-${index}"
                                value="all"
                                placeholder="Ex: 1,3,5 ou 1-5 ou 'all'"
                                class="w-full px-5 py-4 border-2 border-gray-300 rounded-xl focus:ring-4 focus:ring-primary/20 focus:border-primary transition-all text-lg font-medium"
                            >
                            <p class="text-sm text-gray-500 mt-2 flex items-start gap-2">
                                <i class="fas fa-info-circle mt-1"></i>
                                <span><strong>all</strong> (toutes) • <strong>1,3,5</strong> (spécifiques) • <strong>1-5</strong> (plage)</span>
                            </p>
                        </div>
                        
                        <div class="flex gap-3 flex-wrap">
                            <button onclick="selectAllPages(${index})" class="px-5 py-3 bg-gradient-to-r from-secondary to-blue-600 text-white rounded-xl hover:shadow-lg transition-all font-semibold">
                                <i class="fas fa-check-double mr-2"></i>Toutes les pages
                            </button>
                            <button onclick="selectFirstPage(${index})" class="px-5 py-3 bg-gray-200 text-gray-700 rounded-xl hover:bg-gray-300 transition-all font-semibold">
                                <i class="fas fa-file mr-2"></i>Première
                            </button>
                            <button onclick="selectLastPage(${index}, ${file.pages})" class="px-5 py-3 bg-gray-200 text-gray-700 rounded-xl hover:bg-gray-300 transition-all font-semibold">
                                <i class="fas fa-file mr-2"></i>Dernière
                            </button>
                            <button onclick="selectCustomRange(${index}, ${file.pages})" class="px-5 py-3 bg-gray-200 text-gray-700 rounded-xl hover:bg-gray-300 transition-all font-semibold">
                                <i class="fas fa-sliders-h mr-2"></i>Personnalisé
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        `;
        configList.appendChild(configCard);
    });
}

function selectAllPages(index) {
    document.getElementById(`pages-${index}`).value = 'all';
    showNotification('✅ Toutes les pages sélectionnées', 'success', 2000);
}

function selectFirstPage(index) {
    document.getElementById(`pages-${index}`).value = '1';
    showNotification('✅ Première page sélectionnée', 'success', 2000);
}

function selectLastPage(index, totalPages) {
    document.getElementById(`pages-${index}`).value = totalPages.toString();
    showNotification('✅ Dernière page sélectionnée', 'success', 2000);
}

function selectCustomRange(index, totalPages) {
    const current = document.getElementById(`pages-${index}`).value;
    const input = prompt(`Entrez les pages à extraire (Total: ${totalPages} pages)\n\nExemples:\n• all (toutes)\n• 1,3,5 (pages spécifiques)\n• 1-5 (plage)\n• 1-3,7,10-12 (combiné)`, current);

    if (input !== null && input.trim() !== '') {
        document.getElementById(`pages-${index}`).value = input.trim();
        showNotification('✅ Pages personnalisées définies', 'success', 2000);
    }
}

// ============================================================================= 
// EXTRACTION
// ============================================================================= 

function parsePageSelection(selection, totalPages) {
    if (selection.toLowerCase().trim() === 'all') {
        return Array.from({ length: totalPages }, (_, i) => i + 1);
    }

    const pages = new Set();
    const parts = selection.split(',');

    try {
        parts.forEach(part => {
            part = part.trim();

            if (part.includes('-')) {
                const [start, end] = part.split('-').map(n => parseInt(n.trim()));
                if (isNaN(start) || isNaN(end)) throw new Error('Format invalide');
                for (let i = start; i <= Math.min(end, totalPages); i++) {
                    if (i >= 1) pages.add(i);
                }
            } else {
                const pageNum = parseInt(part);
                if (isNaN(pageNum)) throw new Error('Format invalide');
                if (pageNum >= 1 && pageNum <= totalPages) {
                    pages.add(pageNum);
                }
            }
        });

        return Array.from(pages).sort((a, b) => a - b);
    } catch (error) {
        showNotification('⚠️ Format de pages invalide: ' + error.message, 'warning');
        return [];
    }
}

async function startExtraction() {
    // Validation
    if (!currentSession || uploadedFiles.length === 0) {
        showNotification('⚠️ Aucun fichier sélectionné', 'warning');
        return;
    }

    // Récupération de la configuration
    const filesConfig = uploadedFiles.map((file, index) => {
        const pagesInput = document.getElementById(`pages-${index}`).value;
        const pages = parsePageSelection(pagesInput, file.pages);

        return {
            path: file.path,
            filename: file.filename,
            pages: pages
        };
    });

    // Validation des pages
    const totalPages = filesConfig.reduce((sum, f) => sum + f.pages.length, 0);

    if (totalPages === 0) {
        showNotification('⚠️ Aucune page sélectionnée', 'warning');
        return;
    }

    const dpi = parseInt(document.getElementById('dpi-slider').value);

    // Confirmation
    const confirmed = confirm(
        `Lancer l'extraction?\n\n` +
        `📄 ${filesConfig.length} PDF(s)\n` +
        `📋 ${totalPages} page(s)\n` +
        `🎨 ${dpi} DPI\n\n` +
        `Cela peut prendre quelques minutes...`
    );

    if (!confirmed) return;

    // Afficher la section de traitement
    document.getElementById('config-section').classList.add('hidden');
    document.getElementById('processing-section').classList.remove('hidden');
    document.getElementById('processing-section').scrollIntoView({ behavior: 'smooth' });

    // Initialiser les logs
    addLog('═'.repeat(80));
    addLog('🚀 DÉMARRAGE DE L\'EXTRACTION');
    addLog('═'.repeat(80));
    addLog(`📊 Configuration:`);
    addLog(`   • ${filesConfig.length} PDF(s)`);
    addLog(`   • ${totalPages} page(s) à traiter`);
    addLog(`   • ${dpi} DPI`);
    addLog(`   • Session: ${currentSession}`);
    addLog('');

    try {
        // Lancer l'extraction
        const response = await fetch(`${API_BASE}/process`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                session_id: currentSession,
                files: filesConfig,
                dpi: dpi
            })
        });

        const data = await response.json();

        if (data.success) {
            // Démarrer le polling du statut
            startStatusPolling();
        } else {
            throw new Error(data.error || 'Erreur lors du lancement');
        }

    } catch (error) {
        console.error('Extraction error:', error);
        addLog('');
        addLog('❌ ERREUR FATALE: ' + error.message);
        showNotification('❌ Erreur: ' + error.message, 'error');

        setTimeout(() => {
            document.getElementById('processing-section').classList.add('hidden');
            document.getElementById('config-section').classList.remove('hidden');
        }, 3000);
    }
}

function startStatusPolling() {
    if (processingInterval) {
        clearInterval(processingInterval);
    }

    processingInterval = setInterval(async () => {
        try {
            const response = await fetch(`${API_BASE}/status/${currentSession}`);
            const status = await response.json();

            // Mise à jour du progrès
            updateProgress(status.progress || 0, status.message || 'Traitement...');

            // Mise à jour des logs
            if (status.logs && status.logs.length > 0) {
                const logOutput = document.getElementById('log-output');
                const currentLogs = logOutput.textContent.split('\n').length;

                if (status.logs.length > currentLogs) {
                    const newLogs = status.logs.slice(currentLogs);
                    newLogs.forEach(log => {
                        const logLine = document.createElement('div');
                        logLine.textContent = log;
                        logOutput.appendChild(logLine);
                    });
                    logOutput.scrollTop = logOutput.scrollHeight;
                }
            }

            // Vérifier si terminé
            if (status.status === 'completed') {
                clearInterval(processingInterval);
                processingInterval = null;

                addLog('');
                addLog('═'.repeat(80));
                addLog('🎉 EXTRACTION TERMINÉE AVEC SUCCÈS!');
                addLog('═'.repeat(80));

                setTimeout(() => {
                    showResults(status);
                }, 1000);
            } else if (status.status === 'error') {
                clearInterval(processingInterval);
                processingInterval = null;

                addLog('');
                addLog('❌ ERREUR: ' + (status.error || 'Erreur inconnue'));
                if (status.traceback) {
                    addLog(status.traceback);
                }

                showNotification('❌ Erreur lors de l\'extraction', 'error');

                setTimeout(() => {
                    document.getElementById('processing-section').classList.add('hidden');
                    document.getElementById('config-section').classList.remove('hidden');
                }, 5000);
            }

        } catch (error) {
            console.error('Status polling error:', error);
        }
    }, 1000); // Poll toutes les secondes
}

// ============================================================================= 
// RÉSULTATS
// ============================================================================= 

function showResults(data) {
    document.getElementById('processing-section').classList.add('hidden');
    document.getElementById('results-section').classList.remove('hidden');
    document.getElementById('results-section').scrollIntoView({ behavior: 'smooth' });

    // Statistiques
    displayStatistics(data.stats);

    // Aperçus
    displayPreviewTables(data.preview_iata, data.preview_accounting);

    // Images
    displayImages(data.images);

    // Configurer les téléchargements
    document.getElementById('download-iata-btn').onclick = () => downloadFile(data.file1);
    document.getElementById('download-accounting-btn').onclick = () => downloadFile(data.file2);

    showNotification('🎉 Extraction terminée avec succès!', 'success', 5000);
}

function displayStatistics(stats) {
    const statsGrid = document.getElementById('stats-grid');

    const statCards = [
        {
            icon: 'fa-list-alt',
            value: stats.total_lines,
            label: 'Lignes extraites',
            color: 'from-blue-400 to-blue-600',
            bgColor: 'from-blue-50 to-blue-100'
        },
        {
            icon: 'fa-weight-hanging',
            value: `${stats.total_weight.toFixed(0)} kg`,
            label: 'Poids total',
            color: 'from-green-400 to-green-600',
            bgColor: 'from-green-50 to-green-100'
        },
        {
            icon: 'fa-money-bill-wave',
            value: `${stats.total_amount.toFixed(0)} MAD`,
            label: 'Montant total',
            color: 'from-orange-400 to-orange-600',
            bgColor: 'from-orange-50 to-orange-100'
        },
        {
            icon: 'fa-plane',
            value: stats.airlines.length,
            label: 'Compagnies',
            color: 'from-purple-400 to-purple-600',
            bgColor: 'from-purple-50 to-purple-100'
        }
    ];

    statsGrid.innerHTML = statCards.map(card => `
        <div class="bg-gradient-to-br ${card.bgColor} rounded-2xl p-6 border-2 border-${card.color.split('-')[1]}-200 card">
            <div class="flex items-start justify-between mb-4">
                <div class="bg-gradient-to-br ${card.color} p-4 rounded-xl shadow-lg">
                    <i class="fas ${card.icon} text-white text-3xl"></i>
                </div>
            </div>
            <div class="text-3xl font-black text-gray-800 mb-1">${card.value}</div>
            <div class="text-sm text-gray-600 font-semibold">${card.label}</div>
        </div>
    `).join('');
}

function displayPreviewTables(previewIata, previewAccounting) {
    // Table IATA
    if (previewIata && previewIata.length > 0) {
        const tableIata = document.getElementById('preview-table-iata');
        const columns = Object.keys(previewIata[0]);

        // Headers
        tableIata.querySelector('thead').innerHTML = `
            <tr>${columns.map(col => `<th>${col}</th>`).join('')}</tr>
        `;

        // Body
        tableIata.querySelector('tbody').innerHTML = previewIata.map(row => `
            <tr>${columns.map(col => `<td>${row[col] !== null && row[col] !== undefined ? row[col] : 'N/A'}</td>`).join('')}</tr>
        `).join('');
    }

    // Table Comptabilité
    if (previewAccounting && previewAccounting.length > 0) {
        const tableAccounting = document.getElementById('preview-table-accounting');
        const columns = Object.keys(previewAccounting[0]);

        // Headers
        tableAccounting.querySelector('thead').innerHTML = `
            <tr>${columns.map(col => `<th>${col}</th>`).join('')}</tr>
        `;

        // Body
        tableAccounting.querySelector('tbody').innerHTML = previewAccounting.map(row => `
            <tr>${columns.map(col => `<td>${row[col] !== null && row[col] !== undefined ? row[col] : 'N/A'}</td>`).join('')}</tr>
        `).join('');
    }
}

function displayImages(images) {
    const gallery = document.getElementById('image-gallery');

    if (!images || images.length === 0) {
        gallery.innerHTML = '<p class="text-gray-500 text-center py-8">Aucune image disponible</p>';
        return;
    }

    gallery.innerHTML = images.map(img => `
        <div class="relative group">
            <img 
                src="${API_BASE}/view-image/${currentSession}/${img}" 
                alt="${img}"
                onclick="openImageModal('${img}')"
                class="w-full h-48 object-cover rounded-xl shadow-lg cursor-pointer hover:scale-105 transition-transform"
            >
            <div class="absolute bottom-0 left-0 right-0 bg-black/70 text-white p-2 text-xs rounded-b-xl opacity-0 group-hover:opacity-100 transition-opacity">
                ${img}
            </div>
        </div>
    `).join('');
}

function openImageModal(imageName) {
    const modal = document.getElementById('image-modal');
    const modalImg = document.getElementById('image-modal-content');
    const modalTitle = document.getElementById('image-modal-title');

    modal.classList.add('active');
    modalImg.src = `${API_BASE}/view-image/${currentSession}/${imageName}`;
    modalTitle.textContent = imageName;
}

function closeImageModal() {
    document.getElementById('image-modal').classList.remove('active');
}

async function downloadFile(filename) {
    const url = `${API_BASE}/download/${currentSession}/${filename}`;

    try {
        showNotification('📥 Téléchargement en cours...', 'info', 2000);

        const response = await fetch(url);
        const blob = await response.blob();

        const downloadUrl = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = downloadUrl;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        window.URL.revokeObjectURL(downloadUrl);

        showNotification('✅ Fichier téléchargé!', 'success');

    } catch (error) {
        console.error('Download error:', error);
        showNotification('❌ Erreur de téléchargement', 'error');
    }
}

// ============================================================================= 
// SYSTÈME D'ONGLETS
// ============================================================================= 

function setupTabSystem() {
    const tabBtns = document.querySelectorAll('.tab-btn');

    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tabName = btn.dataset.tab;

            // Désactiver tous les onglets
            tabBtns.forEach(b => {
                b.classList.remove('active', 'border-primary', 'text-primary', 'border-b-4');
                b.classList.add('text-gray-500');
            });

            // Activer l'onglet cliqué
            btn.classList.add('active', 'border-primary', 'text-primary', 'border-b-4');
            btn.classList.remove('text-gray-500');

            // Masquer tous les contenus
            document.querySelectorAll('.tab-content').forEach(content => {
                content.classList.add('hidden');
            });

            // Afficher le contenu correspondant
            document.getElementById(`tab-${tabName}`).classList.remove('hidden');
        });
    });
}

// ============================================================================= 
// UI HELPERS
// ============================================================================= 

function updateProgress(percent, text) {
    const progressBar = document.getElementById('progress-bar');
    const progressText = document.getElementById('progress-text');
    const progressPercent = document.getElementById('progress-percent');

    progressBar.style.width = percent + '%';
    progressText.textContent = text;
    progressPercent.textContent = Math.round(percent) + '%';
}

function addLog(message) {
    const logOutput = document.getElementById('log-output');
    const logLine = document.createElement('div');
    logLine.textContent = message;
    logOutput.appendChild(logLine);
    logOutput.scrollTop = logOutput.scrollHeight;
}

function clearLogs() {
    document.getElementById('log-output').innerHTML = '';
    showNotification('🗑️ Logs effacés', 'info', 2000);
}

function showNotification(message, type = 'info', duration = 3000) {
    const colors = {
        success: 'bg-gradient-to-r from-green-500 to-green-600',
        error: 'bg-gradient-to-r from-red-500 to-red-600',
        warning: 'bg-gradient-to-r from-yellow-500 to-yellow-600',
        info: 'bg-gradient-to-r from-blue-500 to-blue-600'
    };

    const icons = {
        success: 'fa-check-circle',
        error: 'fa-times-circle',
        warning: 'fa-exclamation-triangle',
        info: 'fa-info-circle'
    };

    const notification = document.createElement('div');
    notification.className = `fixed top-6 right-6 ${colors[type]} text-white px-8 py-5 rounded-2xl shadow-2xl z-50 transform transition-all duration-300 flex items-center gap-4 max-w-md`;
    notification.innerHTML = `
        <i class="fas ${icons[type]} text-2xl"></i>
        <span class="font-semibold text-lg flex-1">${message}</span>
        <button onclick="this.parentElement.remove()" class="text-white/80 hover:text-white">
            <i class="fas fa-times"></i>
        </button>
    `;

    document.body.appendChild(notification);

    setTimeout(() => {
        notification.style.transform = 'translateX(500px)';
        notification.style.opacity = '0';
        setTimeout(() => notification.remove(), 300);
    }, duration);
}

async function resetApplication() {
    const confirmed = confirm('Êtes-vous sûr de vouloir réinitialiser l\'application?');

    if (!confirmed) return;

    // Arrêter le polling
    if (processingInterval) {
        clearInterval(processingInterval);
        processingInterval = null;
    }

    // Nettoyer la session
    if (currentSession) {
        try {
            await fetch(`${API_BASE}/cleanup/${currentSession}`, {
                method: 'DELETE'
            });
        } catch (error) {
            console.error('Cleanup error:', error);
        }
    }

    // Réinitialiser les variables
    currentSession = null;
    uploadedFiles = [];

    // Réinitialiser l'UI
    document.getElementById('files-list').innerHTML = '';
    document.getElementById('files-list').classList.add('hidden');
    document.getElementById('config-section').classList.add('hidden');
    document.getElementById('processing-section').classList.add('hidden');
    document.getElementById('results-section').classList.add('hidden');
    document.getElementById('file-input').value = '';
    document.getElementById('log-output').innerHTML = '';
    document.getElementById('dpi-slider').value = 200;
    document.getElementById('dpi-value').textContent = '200';
    document.getElementById('dpi-value').className = 'text-5xl font-black gradient-text';

    // Scroll vers le haut
    window.scrollTo({ top: 0, behavior: 'smooth' });

    showNotification('🔄 Application réinitialisée', 'info');
}

// Fermer le modal en cliquant à l'extérieur
window.onclick = function (event) {
    const modal = document.getElementById('image-modal');
    if (event.target === modal) {
        closeImageModal();
    }
}