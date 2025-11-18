#!/usr/bin/env python3
"""
Vishay.com Web Scraper

This script scrapes product information from vishay.com following a specific process:
1. Extract product links from homepage
2. Determine page types and follow appropriate paths
3. Scrape target pages with pagination support
"""

import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import time
import logging
from typing import List, Set, Dict, Optional
import json
import re
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('vishay_scraper.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class VishayeScraper:
    def __init__(self, base_url: str = "https://www.vishay.com/", test_mode: bool = True, headless: bool = True):
        self.base_url = base_url.rstrip('/')
        self.test_mode = test_mode
        self.headless = headless
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        self.visited_urls: Set[str] = set()
        self.scraped_data: List[Dict] = []
        self.temp_results_file = "vishay_temp_results.json"
        self.driver: Optional[webdriver.Chrome] = None
        self.hierarchy_data: Dict[str, Dict] = {}  # Store hierarchical structure
        
    def get_page(self, url: str, max_retries: int = 3) -> Optional[BeautifulSoup]:
        """Fetch and parse a webpage with retry logic"""
        for attempt in range(max_retries):
            try:
                logger.info(f"Fetching: {url} (attempt {attempt + 1}/{max_retries})")
                response = self.session.get(url, timeout=30)
                response.raise_for_status()
                
                # Check if we got a valid HTML response
                content_type = response.headers.get('content-type', '').lower()
                if 'text/html' not in content_type:
                    logger.warning(f"Non-HTML content received: {content_type}")
                    
                soup = BeautifulSoup(response.content, 'html.parser')
                
                # Basic validation - check if we got a valid page
                if not soup.find('html'):
                    logger.warning(f"Invalid HTML structure received from {url}")
                    if attempt < max_retries - 1:
                        time.sleep(2 ** attempt)  # Exponential backoff
                        continue
                        
                return soup
                
            except requests.exceptions.Timeout:
                logger.warning(f"Timeout fetching {url} (attempt {attempt + 1})")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                    continue
            except requests.exceptions.ConnectionError:
                logger.warning(f"Connection error fetching {url} (attempt {attempt + 1})")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                    continue
            except requests.RequestException as e:
                logger.error(f"Error fetching {url}: {e}")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                    continue
            except Exception as e:
                logger.error(f"Unexpected error fetching {url}: {e}")
                break
                
        logger.error(f"Failed to fetch {url} after {max_retries} attempts")
        return None
    
    def setup_driver(self):
        """Setup Selenium WebDriver"""
        if self.driver:
            return  # Driver already initialized
            
        try:
            logger.info("Setting up Selenium WebDriver")
            
            # Setup Chrome options
            chrome_options = Options()
            if self.headless:
                chrome_options.add_argument('--headless')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_argument('--disable-gpu')
            chrome_options.add_argument('--window-size=1920,1080')
            chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36')
            
            # Setup Chrome service
            service = Service(ChromeDriverManager().install())
            
            # Create driver
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            self.driver.implicitly_wait(10)
            
            logger.info("Selenium WebDriver setup completed")
            
        except Exception as e:
            logger.error(f"Failed to setup WebDriver: {e}")
            raise
    
    def cleanup_driver(self):
        """Cleanup Selenium WebDriver"""
        if self.driver:
            try:
                self.driver.quit()
                self.driver = None
                logger.info("Selenium WebDriver cleaned up")
            except Exception as e:
                logger.error(f"Error cleaning up WebDriver: {e}")
    
    def get_page_with_selenium(self, url: str) -> Optional[BeautifulSoup]:
        """Fetch page using Selenium and return BeautifulSoup object"""
        try:
            if not self.driver:
                self.setup_driver()
                
            logger.info(f"Fetching with Selenium: {url}")
            self.driver.get(url)
            
            # Wait for page to load
            WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Get page source and parse with BeautifulSoup
            page_source = self.driver.page_source
            soup = BeautifulSoup(page_source, 'html.parser')
            
            return soup
            
        except TimeoutException:
            logger.error(f"Timeout waiting for page to load: {url}")
            return None
        except WebDriverException as e:
            logger.error(f"WebDriver error fetching {url}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error fetching {url} with Selenium: {e}")
            return None
            
    def extract_homepage_links(self) -> List[str]:
        """Step 1: Find product links from homepage"""
        logger.info("Extracting product links from homepage")
        soup = self.get_page(self.base_url)
        if not soup:
            return []
            
        product_links = []
        
        # Find all elements with class 'vsh-prod-mega'
        home_content_elements = soup.find_all(class_='vsh-prod-mega')
        logger.info(f"Found {len(home_content_elements)} vsh-prod-mega elements")
        
        for content_element in home_content_elements:
            # Find all <a> tags inside this element
            links = content_element.find_all('a', href=True)
            logger.info(f"Found {len(links)} links in vsh-prod-mega element")
            
            for link in links:
                href = link['href']
                full_url = urljoin(self.base_url, href)
                if full_url not in product_links:
                    product_links.append(full_url)
                        
        logger.info(f"Extracted {len(product_links)} product links from homepage")
        return product_links
    
    def extract_breadcrumbs(self, soup: BeautifulSoup, url: str) -> List[str]:
        """Extract breadcrumb navigation from page"""
        breadcrumbs = []
        
        # Try different common breadcrumb selectors
        breadcrumb_selectors = [
            '.breadcrumb a',
            '.breadcrumbs a',
            '[class*="breadcrumb"] a',
            'nav[aria-label="breadcrumb"] a',
            '.nav-breadcrumb a'
        ]
        
        for selector in breadcrumb_selectors:
            breadcrumb_links = soup.select(selector)
            if breadcrumb_links:
                for link in breadcrumb_links:
                    text = link.get_text(strip=True)
                    if text and text.lower() not in ['home', 'homepage', 'en', 'us', 'fr', 'de', 'ja', 'zh', 'es']:
                        breadcrumbs.append(text)
                break
        
        # If no breadcrumbs found, try to infer from URL path
        if not breadcrumbs:
            path_parts = url.replace(self.base_url, '').strip('/').split('/')
            for part in path_parts:
                if part and part.lower() not in ['products', 'category', 'en', 'us', 'fr', 'de', 'ja', 'zh', 'es']:
                    # Clean up URL part to make it readable
                    clean_part = part.replace('-', ' ').replace('_', ' ').title()
                    breadcrumbs.append(clean_part)
        
        # Final cleanup to remove any language codes that might have slipped through
        breadcrumbs = self.clean_breadcrumbs(breadcrumbs)
        
        return breadcrumbs
    
    def clean_breadcrumbs(self, breadcrumbs: List[str]) -> List[str]:
        """Remove language codes and other unwanted items from breadcrumbs"""
        language_codes = ['en', 'us', 'fr', 'de', 'ja', 'zh', 'es', 'it', 'pt', 'ru', 'ko']
        unwanted_items = ['home', 'homepage', 'products', 'category'] + language_codes
        
        cleaned = []
        for crumb in breadcrumbs:
            if crumb and crumb.lower() not in unwanted_items:
                cleaned.append(crumb)
        
        return cleaned
    
    def get_actual_max_pages(self) -> int:
        """Extract total number of items and calculate actual max pages"""
        try:
            # Look for the pagination info div
            pagination_info = self.driver.find_element(By.ID, "Table_vshGenTblPaginationInfo__29nYK")
            info_text = pagination_info.text.strip()
            logger.info(f"Pagination info found: {info_text}")
            
            # Parse text like "Showing 1 to 25 of 174 entries"
            import re
            # Look for pattern "of X entries" where X is the total number
            match = re.search(r'of\s+(\d+)\s+entries', info_text, re.IGNORECASE)
            if match:
                total_items = int(match.group(1))
                logger.info(f"Total items found: {total_items}")
                
                # Extract items per page from "Showing X to Y" pattern
                per_page_match = re.search(r'showing\s+(\d+)\s+to\s+(\d+)', info_text, re.IGNORECASE)
                if per_page_match:
                    start_item = int(per_page_match.group(1))
                    end_item = int(per_page_match.group(2))
                    items_per_page = end_item - start_item + 1
                    logger.info(f"Items per page calculated: {items_per_page} (from {start_item} to {end_item})")
                else:
                    items_per_page = 25  # Default assumption
                    logger.info(f"Using default items per page: {items_per_page}")
                
                # Calculate actual pages needed
                actual_pages = (total_items + items_per_page - 1) // items_per_page  # Ceiling division
                logger.info(f"Calculated pages: {actual_pages} (total items: {total_items}, per page: {items_per_page})")
                return actual_pages
            else:
                logger.warning(f"Could not parse total items from pagination info: {info_text}")
                return 0
                
        except NoSuchElementException:
            logger.warning("Pagination info element not found")
            return 0
        except Exception as e:
            logger.error(f"Error extracting pagination info: {e}")
            return 0
    
    def add_to_hierarchy(self, name: str, url: str, breadcrumbs: List[str]):
        """Add item to hierarchical structure"""
        # Clean breadcrumbs to remove language codes
        breadcrumbs = self.clean_breadcrumbs(breadcrumbs)
        
        if not breadcrumbs:
            return
            
        # Start from root
        current_level = self.hierarchy_data
        
        # Navigate/create the hierarchy based on breadcrumbs
        for i, crumb in enumerate(breadcrumbs[:-1]):  # All except the last item
            if crumb not in current_level:
                # Create new category/subcategory
                current_level[crumb] = {
                    "name": crumb,
                    "url": url if i == len(breadcrumbs) - 2 else "",  # Only set URL for direct parent
                    "sub_topics": {},
                    "breadcrumbs": breadcrumbs[:i+1]
                }
            current_level = current_level[crumb]["sub_topics"]
        
        # Add the final item (product)
        final_name = breadcrumbs[-1]
        if final_name not in current_level:
            current_level[final_name] = {
                "name": final_name,
                "url": url,
                "sub_topics": {},
                "breadcrumbs": breadcrumbs.copy()
            }
    
    def hierarchy_to_list(self, hierarchy_dict: Dict) -> List[Dict]:
        """Convert hierarchical dictionary to list format matching result.json"""
        result = []
        
        for key, value in hierarchy_dict.items():
            item = {
                "name": value["name"],
                "url": value["url"],
                "sub_topics": self.hierarchy_to_list(value["sub_topics"]),
                "breadcrumbs": value["breadcrumbs"]
            }
            result.append(item)
            
        return result
        
    def check_page_type(self, url: str) -> tuple[str, Optional[BeautifulSoup]]:
        """Step 2: Open each link and check page type"""
        soup = self.get_page(url)
        if not soup:
            return "error", None
            
        # Case A: Check for target page table
        target_table = soup.find('table', class_='Table_listTable__2PExR Table_sticky__2oqxs')
        if target_table:
            logger.info(f"Found target page at: {url}")
            return "target", soup
            
        # Case B: Check for gateway divs
        gateway_classes = [
            'Gateway_column1of3__MF1_n',
            'Gateway_column2of3__27HsT', 
            'Gateway_column3of3__3Tk3T'
        ]
        
        for class_name in gateway_classes:
            gateway_divs = soup.find_all('div', class_=class_name)
            if gateway_divs:
                logger.info(f"Found gateway page at: {url}")
                return "gateway", soup
                
        logger.info(f"Unknown page type at: {url}")
        return "unknown", soup
        
    def extract_gateway_links(self, soup: BeautifulSoup) -> List[str]:
        """Extract links from gateway pages"""
        gateway_links = []
        gateway_classes = [
            'Gateway_column1of3__MF1_n',
            'Gateway_column2of3__27HsT',
            'Gateway_column3of3__3Tk3T'
        ]
        
        for class_name in gateway_classes:
            gateway_divs = soup.find_all('div', class_=class_name)
            for div in gateway_divs:
                links = div.find_all('a', href=True)
                for link in links:
                    href = link['href']
                    full_url = urljoin(self.base_url, href)
                    if full_url not in gateway_links:
                        gateway_links.append(full_url)
                        
        logger.info(f"Extracted {len(gateway_links)} links from gateway page")
        return gateway_links
        
    def scrape_target_page(self, url: str, soup: BeautifulSoup, breadcrumbs: List[str] = None) -> List[str]:
        """Step 3: Scrape target page and handle pagination using Selenium"""
        all_items = []
        page_num = 1
        max_pages = 50  # Safety limit to prevent infinite loops
        start_time = time.time()
        
        # Extract breadcrumbs if not provided
        if breadcrumbs is None:
            breadcrumbs = self.extract_breadcrumbs(soup, url)
        
        try:
            # Setup driver if not already done
            if not self.driver:
                self.setup_driver()
            
            # Navigate to the target page
            logger.info(f"Navigating to target page with Selenium: {url}")
            self.driver.get(url)
            
            # Wait for the table to load
            WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "table.Table_listTable__2PExR.Table_sticky__2oqxs"))
            )
            
            # Extract total number of items from pagination info to determine actual max pages
            actual_max_pages = self.get_actual_max_pages()
            if actual_max_pages > 0:
                max_pages = max(max_pages, actual_max_pages)
                logger.info(f"Determined actual max pages: {actual_max_pages}, using: {max_pages}")
            
            while page_num <= max_pages:
                logger.info(f"Scraping target page {page_num}")
                
                # Wait for table to be present and loaded
                try:
                    table_element = WebDriverWait(self.driver, 10).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, "table.Table_listTable__2PExR.Table_sticky__2oqxs"))
                    )
                except TimeoutException:
                    logger.warning(f"No target table found on page {page_num}")
                    break
                
                # Get current page source and parse with BeautifulSoup
                page_source = self.driver.page_source
                current_soup = BeautifulSoup(page_source, 'html.parser')
                
                # Find the target table in the current page
                target_table = current_soup.find('table', class_='Table_listTable__2PExR Table_sticky__2oqxs')
                if not target_table:
                    logger.warning(f"No target table found in parsed HTML on page {page_num}")
                    break
                
                # Extract all items (text inside <a> tags within div.Table_vshSerLnk__H5wPI)
                page_items = []
                # First find all divs with the specific class
                product_divs = target_table.find_all('div', class_='Table_vshSerLnk__H5wPI')
                
                for div in product_divs:
                    # Find <a> tags within each div
                    links = div.find_all('a')
                    for link in links:
                        item_text = link.get_text(strip=True)
                        if item_text:
                            page_items.append(item_text)
                            all_items.append(item_text)
                            
                            # Store hierarchical data for each product
                            product_url = urljoin(self.base_url, link.get('href', ''))
                            self.add_to_hierarchy(item_text, product_url, breadcrumbs + [item_text])
                        
                logger.info(f"Extracted {len(page_items)} items from page {page_num}")
                
                # Step 4: Handle pagination - look for Next button using Selenium
                try:
                    # Look for the Next button
                    next_button = self.driver.find_element(By.CSS_SELECTOR, "button.Table_vshBtn__HoJs9.Table_vshNextBtn__1KHAv")
                    
                    # Check if button is disabled
                    if next_button.get_attribute("disabled") is not None:
                        logger.info("Next button is disabled - no more pages")
                        break
                    
                    # Check if button is clickable
                    if not next_button.is_enabled():
                        logger.info("Next button is not enabled - no more pages")
                        break
                    
                    logger.info(f"Clicking Next button to go to page {page_num + 1}")
                    
                    # Click the Next button
                    self.driver.execute_script("arguments[0].click();", next_button)
                    
                    # Wait for the table to update (wait for any loading indicators to disappear or table to refresh)
                    time.sleep(2)
                    
                    # Wait for new content to load by checking if table content has changed
                    try:
                        # Wait for a brief moment for the table to potentially update
                        WebDriverWait(self.driver, 10).until(
                            EC.presence_of_element_located((By.CSS_SELECTOR, "table.Table_listTable__2PExR.Table_sticky__2oqxs"))
                        )
                    except TimeoutException:
                        logger.warning("Table did not reload after clicking Next button")
                        break
                    
                    page_num += 1
                    time.sleep(1)  # Be respectful with requests
                    
                except NoSuchElementException:
                    logger.info("No Next button found - reached end of pagination")
                    break
                except WebDriverException as e:
                    logger.error(f"Error clicking Next button: {e}")
                    break
                except Exception as e:
                    logger.error(f"Unexpected error during pagination: {e}")
                    break
                    
            if page_num > max_pages:
                logger.warning(f"Reached maximum page limit ({max_pages})")
            
        except Exception as e:
            logger.error(f"Error during Selenium scraping: {e}")
            
        # Save temporary results after completing this target page
        end_time = time.time()
        page_data = {
            "url": url,
            "items_count": len(all_items),
            "unique_items_count": len(set(all_items)),
            "pagination_pages": page_num,
            "items": all_items,
            "scrape_time": round(end_time - start_time, 2),
            "timestamp": time.time()
        }
        
        self.save_temp_results(page_data)
        logger.info(f"Target page completed: {len(all_items)} items from {page_num} pages")
            
        return all_items
        
    def process_url(self, url: str, parent_breadcrumbs: List[str] = None) -> List[str]:
        """Process a single URL and return extracted items"""
        if url in self.visited_urls:
            return []
            
        self.visited_urls.add(url)
        
        page_type, soup = self.check_page_type(url)
        
        if page_type == "target":
            # Extract breadcrumbs for this page
            current_breadcrumbs = self.extract_breadcrumbs(soup, url)
            if parent_breadcrumbs:
                # Combine parent breadcrumbs with current page breadcrumbs
                full_breadcrumbs = parent_breadcrumbs + current_breadcrumbs
            else:
                full_breadcrumbs = current_breadcrumbs
                
            return self.scrape_target_page(url, soup, full_breadcrumbs)
        elif page_type == "gateway":
            # Extract breadcrumbs for gateway page
            gateway_breadcrumbs = self.extract_breadcrumbs(soup, url)
            if parent_breadcrumbs:
                full_breadcrumbs = parent_breadcrumbs + gateway_breadcrumbs
            else:
                full_breadcrumbs = gateway_breadcrumbs
                
            gateway_links = self.extract_gateway_links(soup)
            all_items = []
            for link in gateway_links:
                items = self.process_url(link, full_breadcrumbs)
                all_items.extend(items)
            return all_items
        else:
            return []
            
    def run_scraper(self) -> Dict:
        """Main scraping process"""
        logger.info("Starting Vishay scraper")
        start_time = time.time()
        
        # Clear previous temporary results unless resuming
        if not hasattr(self, 'resume_mode') or not self.resume_mode:
            self.clear_temp_results()
            logger.info("Starting fresh scraping session")
        else:
            logger.info("Resuming from existing temporary results")
        
        # Step 1: Get homepage links
        homepage_links = self.extract_homepage_links()
        if not homepage_links:
            logger.error("No homepage links found")
            return {"error": "No homepage links found"}
            
        # Process each homepage link
        all_scraped_items = []
        links_to_process = homepage_links if not self.test_mode else homepage_links[:1]
        
        for i, link in enumerate(links_to_process, 1):
            try:
                logger.info(f"Processing link {i}/{len(links_to_process)}: {link}")
                items = self.process_url(link)
                all_scraped_items.extend(items)
                # Add delay to be respectful
                time.sleep(1)
                
                # In test mode, stop after first successful scrape
                if self.test_mode and items:
                    logger.info("Test mode: stopping after first successful scrape")
                    break
                    
            except Exception as e:
                logger.error(f"Error processing {link}: {e}")
                continue
        
        # Cleanup Selenium driver
        self.cleanup_driver()
                
        end_time = time.time()
        
        # Consolidate temporary results
        temp_data = self.load_temp_results()
        
        # Convert hierarchy to list format matching result.json
        hierarchical_structure = self.hierarchy_to_list(self.hierarchy_data)
        
        result = {
            "hierarchy": hierarchical_structure,
            "metadata": {
                "total_items_scraped": len(all_scraped_items),
                "unique_items": len(set(all_scraped_items)),
                "homepage_links_found": len(homepage_links),
                "urls_visited": len(self.visited_urls),
                "execution_time_seconds": round(end_time - start_time, 2),
                "target_pages_processed": temp_data.get("total_pages", 0),
                "temp_results_file": self.temp_results_file
            }
        }
        
        logger.info(f"Scraping completed. Found {result['metadata']['unique_items']} unique items from {result['metadata']['target_pages_processed']} target pages")
        return result
        
    def save_temp_results(self, page_data: Dict):
        """Save temporary results after each target page"""
        try:
            # Load existing temp results or create new structure
            temp_data = self.load_temp_results()
            
            # Append new page data
            temp_data["pages"].append(page_data)
            temp_data["total_pages"] = len(temp_data["pages"])
            temp_data["last_updated"] = time.time()
            
            # Save updated temp results
            with open(self.temp_results_file, 'w', encoding='utf-8') as f:
                json.dump(temp_data, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Temporary results saved. Total pages: {temp_data['total_pages']}")
        except Exception as e:
            logger.error(f"Error saving temporary results: {e}")
    
    def load_temp_results(self) -> Dict:
        """Load existing temporary results or create new structure"""
        try:
            with open(self.temp_results_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            # Create new temp results structure
            return {
                "pages": [],
                "total_pages": 0,
                "last_updated": time.time(),
                "scraper_info": {
                    "base_url": self.base_url,
                    "test_mode": self.test_mode
                }
            }
        except Exception as e:
            logger.error(f"Error loading temporary results: {e}")
            return {
                "pages": [],
                "total_pages": 0,
                "last_updated": time.time(),
                "scraper_info": {
                    "base_url": self.base_url,
                    "test_mode": self.test_mode
                }
            }
    
    def clear_temp_results(self):
        """Clear temporary results file"""
        try:
            import os
            if os.path.exists(self.temp_results_file):
                os.remove(self.temp_results_file)
                logger.info("Temporary results file cleared")
        except Exception as e:
            logger.error(f"Error clearing temporary results: {e}")

    def save_results(self, results: Dict, filename: str = "topic_structure.json"):
        """Save results to JSON file"""
        # Save only the hierarchy structure to match result.json format
        hierarchy_data = results.get('hierarchy', [])
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(hierarchy_data, f, indent=4, ensure_ascii=False)
        logger.info(f"Hierarchical structure saved to {filename}")
        
        # Also save the complete results with metadata to a separate file
        metadata_filename = filename.replace('.json', '_metadata.json')
        with open(metadata_filename, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        logger.info(f"Complete results with metadata saved to {metadata_filename}")

def main():
    """Main execution function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Scrape Vishay.com for product information')
    parser.add_argument('--test', action='store_true', help='Run in test mode (limited scraping)')
    parser.add_argument('--output', default='topic_structure.json', help='Output file name')
    parser.add_argument('--url', default='https://www.vishay.com/', help='Base URL to scrape')
    parser.add_argument('--resume', action='store_true', help='Resume from temporary results (keep existing temp data)')
    parser.add_argument('--no-headless', action='store_true', help='Run browser in visible mode (not headless)')
    
    args = parser.parse_args()
    
    scraper = VishayeScraper(base_url=args.url, test_mode=args.test, headless=not args.no_headless)
    
    # Set resume mode if specified
    scraper.resume_mode = args.resume
    
    try:
        if args.test:
            print("Running in TEST mode - limited scraping for validation")
        if args.resume:
            print("RESUME mode - continuing from existing temporary results")
            
        results = scraper.run_scraper()
        scraper.save_results(results, args.output)
        
        metadata = results.get('metadata', {})
        hierarchy = results.get('hierarchy', [])
        
        print(f"\nScraping Summary:")
        print(f"Total unique items found: {metadata.get('unique_items', 0)}")
        print(f"Target pages processed: {metadata.get('target_pages_processed', 0)}")
        print(f"Homepage links processed: {metadata.get('homepage_links_found', 0)}")
        print(f"URLs visited: {metadata.get('urls_visited', 0)}")
        print(f"Execution time: {metadata.get('execution_time_seconds', 0)} seconds")
        print(f"Results saved to: {args.output}")
        print(f"Temporary results saved to: {metadata.get('temp_results_file', 'N/A')}")
        
        if hierarchy:
            print(f"\nHierarchical Structure Summary:")
            print(f"Top-level categories found: {len(hierarchy)}")
            for category in hierarchy[:5]:  # Show first 5 categories
                print(f"- {category['name']} (sub-topics: {len(category['sub_topics'])})")
        
        if args.test:
            print(f"\nTest completed successfully!")
            print(f"To run full scraping, use: python vishay_scraper.py")
            
        print(f"\nNote: Temporary results are saved after each target page for data protection.")
                
    except KeyboardInterrupt:
        logger.info("Scraping interrupted by user")
        print("\nScraping interrupted by user")
        scraper.cleanup_driver()  # Ensure driver is cleaned up
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        print(f"Error: {e}")
        scraper.cleanup_driver()  # Ensure driver is cleaned up
        raise
    finally:
        # Final cleanup to ensure driver is always closed
        scraper.cleanup_driver()

if __name__ == "__main__":
    main()
