"""Drive logistics.sogetone.com with a headless browser: one document d'annonce per dossier line.

The site is filled the way a person does: search the dossier, open it, create a House bill of
lading, add its marchandise, save, validate. Every selector this depends on lives in
``SELECTORS``, because the site's markup decides them; the first runs on the site's test
environment calibrate that dict, and a site redesign means updating it here and nowhere else.

The marchandise reference is a site-side value seen in the walkthrough (``MEDUAEQ972881``), not a
PDF field: until the test environment says otherwise, the row's ``reference`` field (editable in
the review screen) is used verbatim, and an empty one is reported instead of guessed.
"""

import base64
import logging
from dataclasses import dataclass

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Locator, Page, TimeoutError as PlaywrightTimeout

from db.models.import_row import ImportRow
from api.settings import env as settings

logger = logging.getLogger(__name__)

NAVIGATION_TIMEOUT_MS = 30_000
ACTION_TIMEOUT_MS = 15_000

SELECTORS = {
    # Login. The site may not ask twice within a session; the bot logs in when it sees a password field.
    "login_user": "input[type='text'], input[type='email'], input[name*='user' i], input[name*='login' i]",
    "login_password": "input[type='password']",
    "login_submit": "button[type='submit'], input[type='submit'], button:has-text('Se connecter'), button:has-text('Connexion')",
    # The dossier search box: the first text input the home page offers.
    "search_input": "input[type='text']:visible",
    # A result row linking to the dossier, matched on the dossier number itself.
    "dossier_link": "a, td, tr",
    # On the dossier de dépotage page.
    "new_document": "a:has-text('Nouveau document'), button:has-text('Nouveau document')",
    "annonce_reference": "input:below(:text('Référence du document d'annonce'))",
    "add_marchandise": "button:has-text('Nouveau'), button:has-text('Ajouter'), button:has-text('+')",
    "marchandise_save": "button:has-text('Enregistrer')",
    "annonce_validate": "button:has-text('Valider')",
    "annonce_draft": "button:has-text('Enregistrer en brouillon')",
}


class SiteError(RuntimeError):
    """A step of the site walkthrough failed; the message is what the page showed."""


@dataclass
class RowOutcome:
    row_id: int
    ok: bool
    message: str
    screenshot_b64: str | None = None


def annonce_reference(dossier: str) -> str:
    """The reference the site asks for, as the walkthrough shows: the dossier's last two segments ("82/0036")."""
    parts = [part for part in dossier.strip().rstrip("/").split("/") if part]
    return "/".join(parts[-2:]) if len(parts) >= 2 else (parts[0] if parts else "")


async def _fill_by_label(page: Page, label: str, value: str) -> None:
    """Fill the field a label names, whether it is a native label or a grid-style one."""
    field = page.get_by_label(label, exact=False)
    if await field.count() == 0:
        field = page.locator("input, textarea").filter(
            has=page.locator(f"xpath=self::*[ancestor::*[1]//text()[contains(., '{label}')]]")
        )
    await field.first.fill(value, timeout=ACTION_TIMEOUT_MS)


async def _click_first(locator: Locator, description: str) -> None:
    if await locator.count() == 0:
        raise SiteError(f"élément introuvable sur le site : {description}")
    await locator.first.click(timeout=ACTION_TIMEOUT_MS)


class SogetBot:
    def __init__(self) -> None:
        self._playwright = None
        self._browser = None
        self.page: Page | None = None

    async def start(self) -> None:
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=True)
        context = await self._browser.new_context(locale="fr-FR")
        context.set_default_timeout(ACTION_TIMEOUT_MS)
        self.page = await context.new_page()
        self.page.set_default_timeout(ACTION_TIMEOUT_MS)
        await self._login()

    async def _login(self) -> None:
        page = self._page()
        url = settings.logi_site_url
        if not url:
            raise SiteError("LOGI_SITE_URL n'est pas configuré")
        await page.goto(url, timeout=NAVIGATION_TIMEOUT_MS)
        if await page.locator(SELECTORS["login_password"]).count() == 0:
            return  # Already signed in.
        if not settings.logi_site_login or not settings.logi_site_password:
            raise SiteError("LOGI_SITE_LOGIN ou LOGI_SITE_PASSWORD n'est pas configuré")
        await page.locator(SELECTORS["login_password"]).first.fill(settings.logi_site_password)
        user = page.locator(SELECTORS["login_user"]).first
        await user.fill(settings.logi_site_login)
        await _click_first(page.locator(SELECTORS["login_submit"]), "le bouton de connexion")
        await page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT_MS)

    def _page(self) -> Page:
        if self.page is None:
            raise SiteError("le navigateur n'est pas démarré")
        return self.page

    async def open_dossier(self, dossier: str) -> None:
        """Search the dossier number and open the folder page it leads to."""
        page = self._page()
        await page.goto(settings.logi_site_url or "", timeout=NAVIGATION_TIMEOUT_MS)
        search = page.locator(SELECTORS["search_input"]).first
        await search.fill(dossier)
        await search.press("Enter")
        await page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT_MS)
        link = page.locator(SELECTORS["dossier_link"]).filter(has_text=dossier)
        if await link.count() == 0:
            raise SiteError(f"dossier {dossier} introuvable dans la recherche du site")
        await link.first.click()
        await page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT_MS)

    async def create_annonce(self, row: ImportRow) -> None:
        """One document d'annonce (House bill of lading) with its marchandise, then validate."""
        page = self._page()
        await _click_first(page.locator(SELECTORS["new_document"]), "le bouton 'Nouveau document'")
        await page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT_MS)
        await _fill_by_label(page, "Référence du document d'annonce", annonce_reference(row.dossier))

        # The marchandise form: reached through the add button of the Marchandises section.
        await _click_first(page.locator(SELECTORS["add_marchandise"]), "le bouton d'ajout de marchandise")
        await page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT_MS)

        if not row.reference:
            raise SiteError("référence de marchandise absente : complétez-la dans l'écran de vérification")
        await _fill_by_label(page, "Référence", row.reference)
        await _fill_by_label(page, "Code conditionnement", row.conditionnement or "PK")
        await _fill_by_label(page, "Quantité", str(row.quantite or ""))
        await _fill_by_label(page, "Description", row.marchandise)
        await _fill_by_label(page, "Marques et numéros", row.marques)
        if row.poids is not None:
            await _fill_by_label(page, "Poids brut marchandise", f"{row.poids:g}")

        await _click_first(page.locator(SELECTORS["marchandise_save"]), "le bouton 'Enregistrer'")
        await page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT_MS)
        await _click_first(page.locator(SELECTORS["annonce_validate"]), "le bouton 'Valider'")
        await page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT_MS)

    async def screenshot(self) -> str:
        page = self._page()
        raw = await page.screenshot(full_page=False)
        return base64.b64encode(raw).decode("ascii")

    async def stop(self) -> None:
        if self._browser is not None:
            await self._browser.close()
        if self._playwright is not None:
            await self._playwright.stop()


async def fill_row(bot: SogetBot, row: ImportRow) -> RowOutcome:
    """Create one row's document on the site; every failure carries a screenshot."""
    try:
        await bot.open_dossier(row.dossier)
        await bot.create_annonce(row)
        return RowOutcome(row_id=row.id or 0, ok=True, message="document d'annonce créé et validé")
    except (SiteError, PlaywrightTimeout, PlaywrightError) as error:
        logger.warning("fill_row_failed", extra={"row": row.id, "error": str(error)})
        try:
            screenshot = await bot.screenshot()
        except Exception:  # noqa: BLE001 - a screenshot is a bonus, never a failure of its own
            screenshot = None
        return RowOutcome(row_id=row.id or 0, ok=False, message=str(error), screenshot_b64=screenshot)
