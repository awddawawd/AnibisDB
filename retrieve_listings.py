import re
import json
import cloudscraper
from store_listings import store_listings


def get_build_id(html: str) -> str | None:
    """
    Extract the Next.js build ID from the __NEXT_DATA__ script.
    Returns None if not found or parsing fails.
    """
    try:
        match = re.search(
            r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',
            html,
            re.DOTALL
        )
        if not match:
            print("No __NEXT_DATA__ script found in HTML.")
            return None

        data = json.loads(match.group(1))
        return data.get('buildId')
    except json.JSONDecodeError as e:
        print(f"JSON decode error in __NEXT_DATA__: {e}")
        return None
    except Exception as e:
        print(f"Unexpected error extracting build ID: {e}")
        return None


def retrieve_listings() -> list:
    """
    Fetch listings from the anibis.ch search endpoint.
    Returns a list of listing dictionaries, or an empty list on failure.
    """
    scraper = cloudscraper.create_scraper()
    try:
        # 1. Fetch homepage HTML to get build ID
        homepage_response = scraper.get('https://www.anibis.ch/fr/', timeout=10)
        homepage_response.raise_for_status()
        build_id = get_build_id(homepage_response.text)

        if not build_id:
            print("Failed to obtain build ID. Aborting listing retrieval.")
            return []

        # 2. Fetch the JSON data endpoint
        json_url = f'https://www.anibis.ch/_next/data/{build_id}/fr/q.json?lang=fr'
        json_response = scraper.get(json_url, timeout=10)
        json_response.raise_for_status()
        data = json_response.json()

        # 3. Extract queries safely
        queries = data.get("pageProps", {}).get("dehydratedState", {}).get("queries", [])
        if not queries:
            print("No queries found in the JSON response.")
            return []

        # 4. Find the query that contains search listings and extract nodes
        listings = []
        for r in queries:
            if "SearchListingsByConstraints" in r.get("queryHash", ""):
                edges = r.get("state", {}).get("data", {}).get("listings", {}).get("edges", [])
                for edge in edges:
                    node = edge.get("node")
                    if node:  # ensure node exists
                        listings.append(node)
                break  # found the relevant query, exit loop

        print(f"Successfully retrieved {len(listings)} listings.")
        return listings

    except cloudscraper.exceptions.RequestException as e:
        print(f"Network error during request: {e}")
    except json.JSONDecodeError as e:
        print(f"JSON decoding error: {e}")
    except KeyError as e:
        print(f"Missing expected key in response: {e}")
    except Exception as e:
        print(f"Unexpected error while retrieving listings: {e}")

    return []  # empty list on any failure


def main():
    listings = retrieve_listings()
    if not listings:
        print("No listings retrieved. Exiting.")
        return

    try:
        # Store all listings in the database
        store_listings(listings)
        print(f"All {len(listings)} listings stored successfully.")
    except Exception as e:
        print(f"Error storing listings in database: {e}")


if __name__ == "__main__":
    main()