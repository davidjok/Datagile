"""Agente de autenticación en Datalive."""
from core.logger import get_logger
from core.exceptions import AuthError
import config


class AuthAgent:
    def __init__(self, page):
        self.page    = page
        self.context = page.context
        self.log     = get_logger("AuthAgent")

    async def login(self):
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("🔐 Haciendo login...")
        try:
            await self.page.goto(config.URL_LOGIN, wait_until="domcontentloaded")
            
            # Esperar a que el selector de usuario esté visible
            await self.page.wait_for_selector(config.SELECTORS["login"]["usuario"], state="visible", timeout=15000)
            await self.page.wait_for_timeout(1000)  # Esperar que se asienten las animaciones
            
            # Llenar credenciales con verificación para evitar corrupción/autofill incorrecto
            for attempt in range(3):
                await self.page.fill(config.SELECTORS["login"]["usuario"], config.USUARIO)
                await self.page.fill(config.SELECTORS["login"]["password"], config.PASSWORD)
                await self.page.wait_for_timeout(500)
                
                usu_val = await self.page.input_value(config.SELECTORS["login"]["usuario"])
                pass_val = await self.page.input_value(config.SELECTORS["login"]["password"])
                
                if usu_val == config.USUARIO and pass_val == config.PASSWORD:
                    break
                else:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"⚠️ Discrepancia en campos de login (intento {attempt+1}): usuario='{usu_val}', pass='{'***' if pass_val else 'vacío'}'. Reintentando...")
            
            # Enviar formulario
            await self.page.evaluate(config.SELECTORS["login"]["submit_fn"])
            await self.page.wait_for_load_state("domcontentloaded")
            await self.page.wait_for_timeout(3000)
            
            # Esperar que oculte el loader si aparece
            try:
                await self.page.wait_for_selector("#loaderPagina", state="hidden", timeout=30000)
            except Exception:
                pass
                
            await self._cerrar_modal_sucursal()
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("✅ Login OK")
        except Exception as e:
            raise AuthError(f"Login falló: {e}") from e

    async def _cerrar_modal_sucursal(self):
        """Selecciona la primera sucursal, confirma el modal y extrae las autorizadas."""
        try:
            # Esperar que aparezca el select de sucursales (timeout reducido a 5s para usuarios sin modal)
            await self.page.wait_for_selector(
                "#changeSucID", state="attached", timeout=5000
            )
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   Elemento sucursal detectado...")

            # Extraer las sucursales autorizadas del select
            sucursales_autorizadas = await self.page.evaluate("""
                (function() {
                    var sel = document.querySelector('#changeSucID');
                    if (!sel) return [];
                    var opts = [];
                    for (var i = 0; i < sel.options.length; i++) {
                        var val = sel.options[i].value;
                        if (val && val.trim() !== '') {
                            opts.push(val);
                        }
                    }
                    return opts;
                })();
            """)
            
            if sucursales_autorizadas:
                # Usar dinámicamente todas las sucursales devueltas por Datalive para asegurar la integridad total
                config.TODAS_LAS_SUCURSALES = sucursales_autorizadas
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(
                    f"   ✓ Cargadas sucursales autorizadas dinámicamente desde el portal: {len(config.TODAS_LAS_SUCURSALES)}"
                )

            # Seleccionar la primera sucursal disponible y guardar valores antes de confirmar
            await self.page.evaluate("""
                (function() {
                    var sel = document.querySelector('#changeSucID');
                    if (!sel) return;
                    for (var i = 0; i < sel.options.length; i++) {
                        if (sel.options[i].value !== '') {
                            sel.value = sel.options[i].value;
                            sel.dispatchEvent(new Event('change'));
                            window.cached_val = sel.value;
                            window.cached_text = sel.options[sel.selectedIndex].text;
                            break;
                        }
                    }
                })();
            """)
 
            await self.page.wait_for_timeout(500)
 
            # Llamar directamente a la función JS que confirma la sucursal
            await self.page.evaluate("""
                fcn_changeSuc('CONF1');
            """)
 
            await self.page.wait_for_timeout(1000)
 
            # Confirmar el segundo paso usando los valores guardados
            await self.page.evaluate("""
                (function() {
                    var v_IDSucNew = window.cached_val || (document.querySelector('#changeSucID') ? document.querySelector('#changeSucID').value : '4314');
                    var v_sucName  = window.cached_text || (document.querySelector('#changeSucID option:checked') ? document.querySelector('#changeSucID option:checked').text : 'Corrientes');
                    fcn_changeSuc('CONF2', 0, v_IDSucNew, v_sucName);
                })();
            """)
 
            # Esperar que recargue la página
            await self.page.wait_for_load_state("domcontentloaded", timeout=15000)
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   ✓ Sucursal seleccionada, continuando...")

        except Exception as e:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   Modal no apareció o ya estaba cerrado: {e}")
