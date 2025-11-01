document.addEventListener('DOMContentLoaded', () => {

    // --- Références DOM ---
    const form = document.getElementById('contact-form');
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');
    const fileList = document.getElementById('file-list');
    const submitBtn = document.getElementById('submit-btn');
    const statusMessage = document.getElementById('status-message');
    
    const pageSizeSelect = document.getElementById('pageSize');
    const customSizeWrapper = document.getElementById('custom-size-wrapper');
    const customWidthInput = customSizeWrapper.querySelector('[name="customWidth"]');
    const customHeightInput = customSizeWrapper.querySelector('[name="customHeight"]');
    const orientationSelect = document.getElementById('orientation');

    const fontFileInput = document.getElementById('font-file-input');
    const fontFileNameDisplay = document.getElementById('font-file-name');
    const defaultFontName = fontFileNameDisplay.textContent;

    // Références pour la prévisualisation
    const previewContainer = document.getElementById('preview-container');
    const previewImage = document.getElementById('preview-image');
    const downloadLink = document.getElementById('download-link');

    // Données pour corriger le bug du paysage
    const predefinedSizes = {
        "A5": {width: 148, height: 210},
        "A4": {width: 210, height: 297},
        "A3": {width: 297, height: 420},
    };

    // --- Logique de Drag-and-Drop (Images) ---
    
    dropZone.addEventListener('click', () => fileInput.click());

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });
    dropZone.addEventListener('dragleave', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
        
        if (e.dataTransfer.files.length) {
            fileInput.files = e.dataTransfer.files;
            updateFileList();
        }
    });

    fileInput.addEventListener('change', updateFileList);

    function updateFileList() {
        fileList.innerHTML = '';
        if (fileInput.files.length === 0) {
            fileList.innerHTML = '<li>Aucun fichier.</li>';
            return;
        }
        
        const filesArray = Array.from(fileInput.files);
        filesArray.sort((a, b) => a.name.localeCompare(b.name));
        
        for (const file of filesArray) {
            const li = document.createElement('li');
            li.textContent = file.name;
            fileList.appendChild(li);
        }
    }

    // --- Logique (Upload de Police) ---
    fontFileInput.addEventListener('change', () => {
        if (fontFileInput.files.length > 0) {
            fontFileNameDisplay.textContent = fontFileInput.files[0].name;
            fontFileNameDisplay.style.fontStyle = 'normal';
        } else {
            fontFileNameDisplay.textContent = defaultFontName;
            fontFileNameDisplay.style.fontStyle = 'italic';
        }
    });

    // --- Logique pour le bug Paysage ---
    function updateCustomSizeFields() {
        const pageSize = pageSizeSelect.value;
        if (pageSize === 'custom') {
            customSizeWrapper.classList.remove('hidden');
        } else {
            customSizeWrapper.classList.add('hidden');
            const selectedSize = predefinedSizes[pageSize];
            if (selectedSize) {
                const orientation = orientationSelect.value;
                if (orientation === 'landscape') {
                    customWidthInput.value = selectedSize.height;
                    customHeightInput.value = selectedSize.width;
                } else {
                    customWidthInput.value = selectedSize.width;
                    customHeightInput.value = selectedSize.height;
                }
            }
        }
    }
    pageSizeSelect.addEventListener('change', updateCustomSizeFields);
    orientationSelect.addEventListener('change', updateCustomSizeFields);
    updateCustomSizeFields();


    // --- Logique de Soumission (Génération) ---
    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        if (fileInput.files.length === 0) {
            showStatus('Veuillez sélectionner des images.', 'error');
            return;
        }

        showStatus('Génération en cours...', 'pending');
        submitBtn.disabled = true;
        previewContainer.classList.add('hidden');

        const formData = new FormData(form);
        
        try {
            // Construit l'URL avec le préfixe
            const generateUrl = window.APP_SUB_PATH + '/generate';
            
            const response = await fetch(generateUrl, {
                method: 'POST',
                body: formData,
            });

            const result = await response.json();

            if (response.ok && result.success) {
                showStatus('Planche générée !', 'success');
                
                // Reconstruit les URLs complètes
                previewImage.src = window.APP_SUB_PATH + '/' + result.previewUrl + '?t=' + new Date().getTime();
                downloadLink.href = window.APP_SUB_PATH + '/' + result.downloadUrl;
                
                previewContainer.classList.remove('hidden');
            } else {
                showStatus(`Erreur : ${result.error}`, 'error');
            }
        } catch (error) {
            showStatus(`Erreur réseau : ${error.message}`, 'error');
        } finally {
            submitBtn.disabled = false;
        }
    });

    function showStatus(message, type) {
        statusMessage.textContent = message;
        statusMessage.className = type; // 'success', 'error', 'pending'
    }
});