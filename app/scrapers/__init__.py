"""Fontes de vagas disponíveis. Só são coletadas as que estiverem em FONTES_ATIVAS."""
from app.scrapers.catho_scraper import CathoScraper
from app.scrapers.gupy_scraper import GupyScraper
from app.scrapers.infojobs_scraper import InfoJobsScraper
from app.scrapers.vagas_scraper import VagasScraper

SCRAPERS = {
    scraper.SOURCE: scraper
    for scraper in (VagasScraper, InfoJobsScraper, CathoScraper, GupyScraper)
}
