import sqlite3
import json
from typing import List, Dict, Any, Optional

DB_PATH = 'listings.db'


def safe_get(data: Optional[Dict], key: str, default=None):
    """Safely get a value from a dict even if data is None."""
    if data is None:
        return default
    return data.get(key, default)


def create_table(conn: sqlite3.Connection) -> None:
    conn.execute('''
        CREATE TABLE IF NOT EXISTS listings (
            listingID       TEXT PRIMARY KEY,
            title           TEXT,
            body            TEXT,
            postcode        TEXT,
            locationName    TEXT,
            cantonShort     TEXT,
            cantonName      TEXT,
            timestamp       TEXT,
            formattedPrice  TEXT,
            formattedSource TEXT,
            highlighted     INTEGER,
            categoryID      TEXT,
            sellerAlias     TEXT,
            sellerLogoURL   TEXT,
            subscriptionInfo TEXT,
            imageCount      INTEGER,
            thumbnailNormal TEXT,
            thumbnailRetina TEXT,
            seoDeSlug       TEXT,
            seoFrSlug       TEXT,
            seoItSlug       TEXT,
            raw             TEXT
        )
    ''')


def insert_listing(conn: sqlite3.Connection, listing: Dict[str, Any]) -> None:
    # Extract with safe_get to handle None
    postcode_info = listing.get('postcodeInformation') or {}
    canton = postcode_info.get('canton') or {}
    seller = listing.get('sellerInfo') or {}
    thumb = listing.get('thumbnail') or {}
    seo = listing.get('seoInformation') or {}
    primary_cat = listing.get('primaryCategory') or {}

    # Images: ensure it's a list, else empty
    images = listing.get('images')
    if images is None:
        images = []
    image_count = len(images)

    highlighted = 1 if listing.get('highlighted') else 0

    subscription = seller.get('subscriptionInfo')
    subscription_json = json.dumps(subscription) if subscription is not None else None

    raw_json = json.dumps(listing, ensure_ascii=False)

    conn.execute('''
        INSERT OR REPLACE INTO listings (
            listingID, title, body, postcode, locationName,
            cantonShort, cantonName, timestamp, formattedPrice,
            formattedSource, highlighted, categoryID,
            sellerAlias, sellerLogoURL, subscriptionInfo,
            imageCount, thumbnailNormal, thumbnailRetina,
            seoDeSlug, seoFrSlug, seoItSlug, raw
        ) VALUES (
            :listingID, :title, :body, :postcode, :locationName,
            :cantonShort, :cantonName, :timestamp, :formattedPrice,
            :formattedSource, :highlighted, :categoryID,
            :sellerAlias, :sellerLogoURL, :subscriptionInfo,
            :imageCount, :thumbnailNormal, :thumbnailRetina,
            :seoDeSlug, :seoFrSlug, :seoItSlug, :raw
        )
    ''', {
        'listingID': listing.get('listingID'),
        'title': listing.get('title'),
        'body': listing.get('body'),
        'postcode': postcode_info.get('postcode'),
        'locationName': postcode_info.get('locationName'),
        'cantonShort': canton.get('shortName'),
        'cantonName': canton.get('name'),
        'timestamp': listing.get('timestamp'),
        'formattedPrice': listing.get('formattedPrice'),
        'formattedSource': listing.get('formattedSource'),
        'highlighted': highlighted,
        'categoryID': primary_cat.get('categoryID'),
        'sellerAlias': seller.get('alias'),
        'sellerLogoURL': seller.get('logoURL'),
        'subscriptionInfo': subscription_json,
        'imageCount': image_count,
        'thumbnailNormal': (thumb.get('normalRendition') or {}).get('src'),
        'thumbnailRetina': (thumb.get('retinaRendition') or {}).get('src'),
        'seoDeSlug': seo.get('deSlug'),
        'seoFrSlug': seo.get('frSlug'),
        'seoItSlug': seo.get('itSlug'),
        'raw': raw_json,
    })


def store_listings(listings: List[Dict[str, Any]], db_path: str = DB_PATH) -> None:
    conn = sqlite3.connect(db_path)
    try:
        create_table(conn)
        for i, listing in enumerate(listings, 1):
            try:
                insert_listing(conn, listing)
            except Exception as e:
                print(f"Error inserting listing {i} (ID: {listing.get('listingID', 'unknown')}): {e}")
                continue  # skip this listing and continue with the next
        conn.commit()
        print(f"Successfully stored {len(listings)} listings in {db_path}")
    except Exception as e:
        conn.rollback()
        print(f"Database transaction failed: {e}")
        raise
    finally:
        conn.close()