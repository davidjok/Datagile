/**
 * react_interceptor.js
 * ====================
 * Script de Javascript inyectado para realizar bypass sobre el renderizado de React en Metabase.
 * Actualiza dinámicamente el título de la página, el favicon e inyecta los logotipos corporativos
 * de Agilearning y Tienda de Empanadas en el Login y el Navbar de forma co-branded.
 * El logotipo de Agilearning se dibuja en SVG y se adapta al color claro/oscuro del sistema del usuario.
 */
(function() {
    // 1. Cambiar Título Dinámicamente (React-resistant)
    function checkTitle() {
        const targetTitle = "Agilearning | Auditoría TDE";
        if (document.title !== targetTitle) {
            document.title = targetTitle;
        }
    }

    // 2. Forzar Favicon de Agilearning
    function checkFavicon() {
        const faviconUrl = "data:image/x-icon;base64,AAABAAEAEBAAAAEAIABoQgAAFgAAACgAAAAQAAAAIAAAAAEAIAAAAAAAAAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD///8A////AP///wD///8A////AP///wD///8A////AP///wD///8A////AP///wD///8A////AP///wD///8A////AP///wD///8AeXl5/3l5ef+5ubn/uamq/3t7e/+5ubn/uamq/3t7e/+5ubn/uamq/3l5ef95eXn/////AP///wD///8A////AP///wDHx8f/uamq/7m5uf+5qan/uamq/7m5uf+5qan/uamq/7m5uf+5qan/x8fH/////wD///8A////AP///wD///8Auamq/7m5uf+5qan/uamq/7m5uf+5qan/uamq/7m5uf+5qan/uamq/////8A////AP///wD///8A////ALm5uf+5qan/uamq/7m5uf+5qan/uamq/7m5uf+5qan/uamq/7m5uf+5qan/////AP///wD///8A////AP///wC5qan/uamq/7m5uf+5qan/uamq/7m5uf+5qan/uamq/7m5uf+5qan/////wD///8A////AP///wD///8Auamq/7m5uf+5qan/uamq/7m5uf+5qan/uamq/7m5uf+5qan/uamq/////8A////AP///wD///8A////ALm5uf+5qan/uamq/7m5uf+5qan/uamq/7m5uf+5qan/uamq/7m5uf+5qan/////AP///wD///8A////AP///wD///8A////AP///wD///8A////AP///wD///8A////AP///wD///8A////AP///wD///8A";
        let link = document.querySelector("link[rel*='icon']");
        if (!link) {
            link = document.createElement("link");
            link.type = "image/x-icon";
            link.rel = "shortcut icon";
            document.getElementsByTagName("head")[0].appendChild(link);
        }
        if (link.getAttribute("href") !== faviconUrl) {
            link.setAttribute("href", faviconUrl);
        }
    }

    // Marca gráfica SVG de Agilearning (Caja azul con hexágono 3D blanco en líneas vectoriales)
    const AGI_SVG_MARK = `
        <svg viewBox="0 0 100 100" class="agi-svg-logo">
            <rect width="100" height="100" rx="20" fill="#2b76e5"/>
            <path d="M50 20 L76 35 L76 65 L50 80 L24 65 L24 35 Z" fill="none" stroke="white" stroke-width="8" stroke-linejoin="round"/>
            <path d="M50 35 L62 42 L62 58 L50 65 L38 58 L38 42 Z" fill="none" stroke="white" stroke-width="6" stroke-linejoin="round"/>
            <line x1="50" y1="20" x2="50" y2="35" stroke="white" stroke-width="6"/>
            <line x1="76" y1="35" x2="62" y2="42" stroke="white" stroke-width="6"/>
            <line x1="76" y1="65" x2="62" y2="58" stroke="white" stroke-width="6"/>
            <line x1="50" y1="80" x2="50" y2="65" stroke="white" stroke-width="6"/>
            <line x1="24" y1="65" x2="38" y2="58" stroke="white" stroke-width="6"/>
            <line x1="24" y1="35" x2="38" y2="42" stroke="white" stroke-width="6"/>
        </svg>
    `;

    // 3. Inyectar Co-Branding en el Login
    function checkLoginLogo() {
        const form = document.querySelector('div[data-testid="login-page"] form') || document.querySelector('form');
        let loginCard = null;
        if (form) {
            loginCard = form.closest('.e1ebu52w2') || 
                        form.closest('[class*="e1ebu52w2"]') || 
                        form.closest('.emotion-1ui41ve') || 
                        form.closest('.Login-card') || 
                        form.closest('.LoginContainer form') ||
                        form.parentElement.parentElement.parentElement;
        }

        if (loginCard) {
            // Asegurar que la clase personalizada de branding esté en el contenedor
            if (!loginCard.classList.contains('tde-login-card')) {
                loginCard.classList.add('tde-login-card');
            }

            const isDarkMode = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
            const version = "v=8";

            // Logotipo del cliente: Tienda de Empanadas
            let clientLogo = document.querySelector('.client-logo-wrapper');
            if (!clientLogo) {
                clientLogo = document.createElement('div');
                clientLogo.className = 'client-logo-wrapper';
                clientLogo.innerHTML = `<img id="client-logo-img" src="${isDarkMode ? '/logo_client_dark.png?' + version : '/logo_client_light.png?' + version}" alt="Tienda de Empanadas">`;
                loginCard.insertBefore(clientLogo, loginCard.firstChild);
            } else {
                // Actualizar dinámicamente si cambia el tema claro/oscuro
                const clientImg = document.getElementById('client-logo-img');
                if (clientImg) {
                    const expectedSrc = isDarkMode ? '/logo_client_dark.png?' + version : '/logo_client_light.png?' + version;
                    if (clientImg.getAttribute('src') !== expectedSrc) {
                        clientImg.setAttribute('src', expectedSrc);
                    }
                }
            }
            
            // Logotipo co-branded: Agilearning en la base
            let agiCoBrand = document.querySelector('.agilearning-co-brand');
            if (!agiCoBrand) {
                agiCoBrand = document.createElement('div');
                agiCoBrand.className = 'agilearning-co-brand';
                agiCoBrand.innerHTML = `<img id="agi-co-brand-img" src="${isDarkMode ? '/logo_brand_dark.png?' + version : '/logo_brand_light.png?' + version}" alt="Agilearning">`;
                loginCard.appendChild(agiCoBrand);
            } else {
                // Actualizar dinámicamente si cambia el tema claro/oscuro
                const agiImg = document.getElementById('agi-co-brand-img');
                if (agiImg) {
                    const expectedSrc = isDarkMode ? '/logo_brand_dark.png?' + version : '/logo_brand_light.png?' + version;
                    if (agiImg.getAttribute('src') !== expectedSrc) {
                        agiImg.setAttribute('src', expectedSrc);
                    }
                }
            }
        }
    }

    // 4. Inyectar Co-Branding en el Navbar (Bypass React Navigation)
    function checkNavbarLogo() {
        const navHomeLink = document.querySelector('a[href="/"]') || 
                            document.querySelector('a[href="./"]') ||
                            document.querySelector('div[class*="LogoContainer"] a');
                            
        if (navHomeLink) {
            const isDarkMode = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
            const version = "v=8";
            let customNavLogo = document.querySelector('.agilearning-nav-logo-container');
            
            if (!customNavLogo) {
                // Remover logotipos nativos internos
                while (navHomeLink.firstChild) {
                    navHomeLink.removeChild(navHomeLink.firstChild);
                }
                
                customNavLogo = document.createElement('div');
                customNavLogo.className = 'agilearning-nav-logo-container';
                customNavLogo.innerHTML = `<img id="agi-nav-logo-img" src="${isDarkMode ? '/logo_brand_dark.png?' + version : '/logo_brand_light.png?' + version}" alt="Agilearning">`;
                navHomeLink.appendChild(customNavLogo);
            } else {
                // Actualizar dinámicamente si cambia el tema claro/oscuro
                const agiNavImg = document.getElementById('agi-nav-logo-img');
                if (agiNavImg) {
                    const expectedSrc = isDarkMode ? '/logo_brand_dark.png?' + version : '/logo_brand_light.png?' + version;
                    if (agiNavImg.getAttribute('src') !== expectedSrc) {
                        agiNavImg.setAttribute('src', expectedSrc);
                    }
                }
            }
        }
    }

    // Intervalo de reinyección periódica resistente a los renders de React
    setInterval(function() {
        checkTitle();
        checkFavicon();
        checkLoginLogo();
        checkNavbarLogo();
    }, 500);
})();
