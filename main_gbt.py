import datetime
from playwright.sync_api import sync_playwright
from dataclasses import dataclass, asdict, field
import pandas as pd
import argparse
import os
import sys
import re

@dataclass
class Business:
    name: str = None
    address: str = None
    category: str = None
    location: str = None
    latitude: float = None
    longitude: float = None
    
    def __hash__(self):
        return hash(f"{str(self.name)}{str(self.address)}")

@dataclass
class BusinessList:
    business_list: list[Business] = field(default_factory=list)
    _seen_businesses: set = field(default_factory=set, init=False)
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    save_at = os.path.join('GMaps_Data', today)
    
    def __post_init__(self):
        os.makedirs(self.save_at, exist_ok=True)

    def add_business(self, business: Business):
        if business.name and business.address and business.address != "N/A":
            business_hash = hash(business)
            if business_hash not in self._seen_businesses:
                self.business_list.append(business)
                self._seen_businesses.add(business_hash)
    
    def dataframe(self):
        return pd.json_normalize(
            (asdict(business) for business in self.business_list), sep="_"
        )

    def save_to_excel(self, filename):
        self.dataframe().to_excel(f"{self.save_at}/{filename}.xlsx", index=False)

    def save_to_csv(self, filename):
        self.dataframe().to_csv(f"{self.save_at}/{filename}.csv", index=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("queries", nargs="*", help="Search queries (e.g., 'restaurants in Paris')")
    parser.add_argument("-t", "--total", type=int, default=1000000, help="Max results per search")
    args = parser.parse_args()
    
    if args.queries:
        search_list = args.queries
    else:
        input_file = "input.txt"
        if os.path.exists(input_file):
            with open(input_file, "r", encoding="utf-8") as f:
                search_list = [line.strip() for line in f if line.strip()]
        else:
            print("Please provide search queries via arguments or input.txt")
            sys.exit()

    total = args.total
    results_locator = '//div[contains(@class,"Nv2PK")]'
    scrollable_div_xpath = '//div[@role="feed"]'
    
    print("Initializing Playwright...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page(locale="en-GB")
        page.goto("https://www.google.com/maps", timeout=60000)
        
        for search_for in search_list:
            print(f"\n----- Processing: {search_for} -----")
            page.locator('//input[@id="searchboxinput"]').fill(search_for)
            page.keyboard.press("Enter")
            page.wait_for_timeout(5000)

            # 📌 Scroll all results
            last_count = 0
            while True:
                page.locator(scrollable_div_xpath).evaluate("el => el.scrollBy(0, el.scrollHeight)")
                page.wait_for_timeout(3000)
                new_count = page.locator(results_locator).count()
                if new_count == last_count:
                    break
                last_count = new_count
                if new_count >= total:
                    break
            print(f"Total results loaded: {last_count}")
            
            business_list = BusinessList()
            for i in range(min(last_count, total)):
                business = Business()
                try:
                    listing = page.locator(results_locator).nth(i)
                    link_elem = listing.locator('.hfpxzc')
                    href = link_elem.get_attribute("href")

                    if href:
                        # ✅ نطلع الإحداثيات من الـ href
                        match = re.search(r'!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)', href)
                        if match:
                            business.latitude = float(match.group(1))
                            business.longitude = float(match.group(2))

                    # 📌 نجيب الاسم
                    if listing.locator('.qBF1Pd').count() > 0:
                        business.name = listing.locator('.qBF1Pd').inner_text().strip()

                    # 📌 نجيب العنوان (لو متوفر)
                    if listing.locator('.W4Efsd').count() > 0:
                        business.address = listing.locator('.W4Efsd').nth(-1).inner_text()
                    else:
                        business.address = "N/A"

                    business.category = search_for.split(' in ')[0].strip()
                    business.location = search_for.split(' in ')[-1].strip()

                except Exception as e:
                    print(f"Error at result {i+1}: {e}")
                
                business_list.add_business(business)

            safe_filename = search_for.replace(" ", "_")
            business_list.save_to_excel(safe_filename)
            business_list.save_to_csv(safe_filename)
            print(f"✅ Saved {len(business_list.business_list)} results for {search_for}")

        browser.close()


if __name__ == "__main__":
    main()
