import os
import time
import re
from seleniumwire import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
 
# Paths & parameters are created: code defines list of invoices, number of invoices that will be searched, waiting time and destination where invoices will be downloaded
INVOICE_FILE = r"invoice_file_path"
BATCH_SIZE = 11
WAIT_TIME = 120
DOWNLOAD_FOLDER = r"destination_folder_path"
 
# This line creates download folder if it doesn't exist
os.makedirs(DOWNLOAD_FOLDER, exist_ok=True)

# Code maximizes Chrome window for better visibility
options = Options()
options.add_argument("--start-maximized")

# Code opens Chrome
driver = webdriver.Chrome(service=Service(), options=options)
 
# Code defines function for loading invoices from a text file
def read_invoice_numbers(file_path):
    with open(file_path, 'r') as f:
        return [line.strip() for line in f if line.strip()]

# Code defines a functions which breaks invoice list into 11-invoices long batches that fits Bottomline's dropdown length
def chunks(lst, size):
    for i in range(0, len(lst), size):
        yield lst[i:i + size]

# Code defines a function which sets dropdown to "any of the words", enters invoice numbers and submits the query
def search_invoices(driver, invoice_batch):
    print("✅ Searching invoices...")
 
    invoice_dropdown = Select(WebDriverWait(driver, WAIT_TIME).until(
        EC.presence_of_element_located((By.XPATH, "//select[@id='combo876']"))
    ))
    invoice_dropdown.select_by_visible_text("any of the words")
 
    invoice_input = driver.find_element(By.XPATH, "//input[@id='text876']")
    invoice_input.clear()
    invoice_input.send_keys(" ".join(invoice_batch))
 
    submit_btn = WebDriverWait(driver, WAIT_TIME).until(
        EC.element_to_be_clickable((By.XPATH, "//input[@type='button' and @value='Submit Query']")))
    submit_btn.click()
    time.sleep(5)

# Code defines a function which scans captured requests while avoiding saving little, 1 KB placeholders
def download_pdf_from_requests(driver, invoice_number):
    for request in driver.requests:
        if (
            request.response and
            request.response.status_code == 200 and
            re.search(r'\.pdf($|\?)', request.url, re.IGNORECASE)
        ):
            print(f"📎 PDF URL: {request.url}")
            try:
                body = request.response.body
                if body and len(body) > 1000:  
                    file_path = os.path.join(DOWNLOAD_FOLDER, f"{invoice_number}.pdf")
                    with open(file_path, 'wb') as f:
                        f.write(body)
                    print(f"✅ PDF saved: {file_path}")
                    return
                else:
                    print(f"⚠️ PDF body too small or empty: {len(body)} bytes")
            except Exception as e:
                print(f"❌ Failed to save PDF for {invoice_number}: {e}")
    print(f"⚠️ No valid PDF request found for {invoice_number}")
 
# Code defines a function which waits for the results table, goes row by row, opens "View document" for each invoice separately, saves it, and then goes to the next invoice
def download_and_rename_top_files(driver, invoice_batch):
    WebDriverWait(driver, WAIT_TIME).until(
        EC.presence_of_element_located((By.XPATH, "//table"))
    )
 
    rows = driver.find_elements(By.XPATH, "//table//tr[td[2]]")
    seen_invoice_numbers = set()
 
    for row in rows:
        try:
            invoice_number = row.find_element(By.XPATH, ".//td[2]").text.strip()
 
            if invoice_number not in invoice_batch or invoice_number in seen_invoice_numbers:
                continue
 
            seen_invoice_numbers.add(invoice_number)
            print(f"🧾 Processing invoice {invoice_number}")
 
            original_window = driver.current_window_handle
            before_windows = driver.window_handles
 
            driver.requests.clear()
 
            file_link = row.find_element(By.XPATH, ".//a[@title='View document']")
            file_link.click()
 
            WebDriverWait(driver, 10).until(
                lambda d: len(d.window_handles) > len(before_windows)
            )
            new_window = [w for w in driver.window_handles if w not in before_windows][0]
            driver.switch_to.window(new_window)
            print("🪟 Switched to new window.")
 
            WebDriverWait(driver, WAIT_TIME).until(lambda d: "index.fsp" in d.current_url)
            time.sleep(4)  
 
            timeout = time.time() + 10
            found_request = None
            while time.time() < timeout:
                pdf_requests = [
                    r for r in driver.requests
                    if r.response
                    and r.response.status_code == 200
                    and r.response.headers.get("Content-Type", "").lower().startswith("application/pdf")
                    and len(r.response.body or b"") > 1000
                ]
                if pdf_requests:
                    found_request = pdf_requests[-1]  
                    break
                time.sleep(0.5)
 
            if found_request:
                file_path = os.path.join(DOWNLOAD_FOLDER, f"{invoice_number}.pdf")
                with open(file_path, "wb") as f:
                    f.write(found_request.response.body)
                print(f"✅ PDF saved: {file_path}")
            else:
                print(f"⚠️ No valid PDF found for invoice {invoice_number}")
 
            driver.close()
            driver.switch_to.window(original_window)
            time.sleep(1)
 
        except Exception as e:
            print(f"⚠️ Skipping invoice {invoice_number} due to error:\n{e}\n")
 
# After preparation, code firstly load all invoice numbers and split them into batches
invoice_numbers = read_invoice_numbers(INVOICE_FILE)
invoice_batches = list(chunks(invoice_numbers, BATCH_SIZE))

# Secondly, codes asks user to log in Bottomline and press ENTER once ready
input("🔑 Please log in and open the invoice search page in Chrome. Then press ENTER to continue...")

# Then code runs all previously defined functions and after finishing a batch of invoices it comes to the search page and then proceeds with the next bathc
for batch in invoice_batches:
    print(f"\n🔍 Processing batch: {batch}")
    search_invoices(driver, batch)
    download_and_rename_top_files(driver, batch)
    time.sleep(2)
 
    try:
        search_link = WebDriverWait(driver, WAIT_TIME).until(
            EC.element_to_be_clickable((By.XPATH, "//a[text()='Search']"))
        )
        search_link.click()
        time.sleep(3)
    except Exception as e:
        print(f"⚠️ Failed to return to search page: {e}")
        
# Finally, once finished code informs the user of the completion of the process
print("\n🎉 All done! Invoices downloaded and renamed.")
driver.quit()

