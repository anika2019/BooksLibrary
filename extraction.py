import csv
import re

import pandas as pd
from selenium.webdriver import Chrome, ChromeOptions
from selenium.webdriver.common.by import By


def get_data(url) -> pd.DataFrame:
    browser_options = ChromeOptions()
    browser_options.headless = True

    driver = Chrome(options=browser_options)
    driver.get(url)

    element = driver.find_element(By.LINK_TEXT, "Humor")
    element.click()

    books = driver.find_elements(By.CSS_SELECTOR, ".product_pod")
    data = []
    for book in books:
        title = book.find_element(By.CSS_SELECTOR, "h3 > a")
        price = book.find_element(By.CSS_SELECTOR, ".price_color")
        stock = book.find_element(By.CSS_SELECTOR, ".instock.availability")
        price_raw = price.text
        price_clean = re.sub(r"[^0-9.]", "", price_raw).strip()
        book_item = {
            "title": title.get_attribute("title"),
            "price": price_clean,
            "stock": stock.text,
        }
        data.append(book_item)

    driver.quit()
    return pd.DataFrame(data)


def main():
    df = get_data("https://books.toscrape.com/")
    # QUOTE_ALL avoids ParserError when titles contain commas
    df.to_csv("booksinfo.csv", index=False, quoting=csv.QUOTE_ALL)
    print(df)


if __name__ == "__main__":
    main()
