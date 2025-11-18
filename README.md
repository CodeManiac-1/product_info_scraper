# Vishay.com Web Scraper

A Python web scraper designed to extract product information from Vishay.com following a specific multi-step process.

## Features

- **Homepage Link Extraction**: Finds product links from Vishay homepage
- **Intelligent Page Detection**: Automatically determines if pages are target pages or gateway pages
- **Target Page Scraping**: Extracts product information from table-based pages
- **JavaScript Pagination Support**: Uses Selenium to handle dynamic "Next" button navigation
- **Temporary Results Saving**: Saves progress after each target page completion
- **Resume Capability**: Continue scraping from where you left off
- **Error Handling**: Robust error handling with retry logic
- **Test Mode**: Limited scraping for validation and testing
- **Headless/Visible Mode**: Choose between headless or visible browser operation
- **Logging**: Comprehensive logging to file and console

## Installation

1. Install required dependencies:
```bash
pip install -r requirements.txt
```

## Usage

### Basic Usage
```bash
python vishay_scraper.py
```

### Test Mode (Recommended First)
```bash
python vishay_scraper.py --test
```

### Custom Options
```bash
python vishay_scraper.py --output my_results.json --url https://www.vishay.com/ --no-headless
```

## Command Line Options

- `--test`: Run in test mode (limited scraping for validation)
- `--output FILENAME`: Specify output JSON file (default: vishay_results.json)
- `--url URL`: Specify base URL to scrape (default: https://www.vishay.com/)
- `--resume`: Resume from existing temporary results
- `--no-headless`: Run browser in visible mode (useful for debugging)

## How It Works

The scraper follows this process:

1. **Homepage Analysis**: Extracts product links from elements with class `vsh-mm-home-content` → `vsh-prod-mega`

2. **Page Type Detection**:
   - **Target Page**: Contains table with class `Table_listTable__2PExR Table_sticky__2oqxs`
   - **Gateway Page**: Contains divs with classes `Gateway_column1of3__MF1_n`, `Gateway_column2of3__27HsT`, or `Gateway_column3of3__3Tk3T`

3. **Data Extraction**: Scrapes product names from target page tables

4. **JavaScript Pagination**: Uses Selenium WebDriver to click "Next" buttons (class `Table_vshBtn__HoJs9 Table_vshNextBtn__1KHAv`) and handle dynamic content loading

## Output

Results are saved as JSON with the following structure:
```json
{
  "total_items_scraped": 1250,
  "unique_items": 1200,
  "homepage_links_found": 15,
  "urls_visited": 45,
  "execution_time_seconds": 120.5,
  "items": ["Product 1", "Product 2", ...]
}
```

## Logging

- Console output shows progress and summary
- Detailed logs saved to `vishay_scraper.log`
- Includes timestamps, error details, and performance metrics

## Error Handling

- Automatic retry with exponential backoff
- Graceful handling of network issues
- Skips problematic pages and continues
- Comprehensive error logging

## Respectful Scraping

- Includes delays between requests
- Uses appropriate User-Agent headers
- Implements request timeouts
- Respects server response times
