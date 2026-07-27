import sqlite3
import time
import logging
import json
import random
import os
from typing import Set, List, Dict, Any

# import your existing functions
from retrieve_listings import retrieve_listings
from store_listings import store_listings

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Database and Config paths
DB_PATH = 'listings.db'
CONFIG_PATH = 'sentinel_config.json'

# Sentinel configuration bounds & thresholds
MIN_DELAY = 10.0            # minimum delay
MAX_DELAY = 600.0           # <--- CHANGE THIS: Max 10 minutes (600s) instead of 1 hour!
DELAY_SCALE_UP = 1.5        
DELAY_SCALE_DOWN = 0.8      
NEW_THRESHOLD = 5           # Speed up if we find even 1 new listing
MISSED_THRESHOLD = 30

def load_config() -> dict:
    """Load the configuration from an external JSON file. Creates it if it doesn't exist."""
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load config: {e}. Falling back to defaults.")
    
    # Default config if file is missing or corrupted
    default_config = {"initial_delay": 60.0}
    save_config(default_config)
    return default_config

def save_config(config: dict):
    """Save the configuration to an external JSON file."""
    try:
        with open(CONFIG_PATH, 'w') as f:
            json.dump(config, f, indent=4)
    except Exception as e:
        logger.error(f"Failed to save config: {e}")

def get_jittered_time(base_time: float) -> float:
    """Add randomness to a static time to avoid scraper detection."""
    # Adds a random variance of +/- 15% to the time
    variance = random.uniform(0.85, 1.15)
    return base_time * variance

def get_existing_ids(conn: sqlite3.Connection) -> Set[str]:
    """Return a set of all listingID already in the database."""
    cursor = conn.execute('SELECT listingID FROM listings')
    return {row[0] for row in cursor.fetchall()}

def adjust_delay(current_delay: float, new_count: int, config: dict) -> float:
    """Adjust delay based on how many new listings were found, and handle the >30 threshold."""
    
    if new_count >= MISSED_THRESHOLD:
        new_base = max(config.get("initial_delay", 60.0) * DELAY_SCALE_DOWN, MIN_DELAY)
        config["initial_delay"] = new_base
        save_config(config)
        logger.warning(f"CRITICAL: Found {new_count} new listings! We missed the rush. "
                       f"Permanently decreased base initial_delay to {new_base:.1f}s")
        
        # FORCE CURRENT DELAY DOWN IMMEDIATELY
        # Instead of letting it slowly decay from MAX_DELAY, force it straight to the new base!
        return new_base
        
    # Standard dynamic delay adjustments
    if new_count >= NEW_THRESHOLD:
        # Many new listings -> check more frequently
        new_delay = max(current_delay * DELAY_SCALE_DOWN, MIN_DELAY)
        logger.info(f"Found {new_count} new listings -> decreasing current delay to {new_delay:.1f}s")
    else:
        # Few or no new listings -> check less frequently
        new_delay = min(current_delay * DELAY_SCALE_UP, MAX_DELAY)
        logger.info(f"Found {new_count} new listings -> increasing current delay to {new_delay:.1f}s")
        
    return new_delay

def run_sentinel():
    """Main loop: fetch, detect new, store, adjust delay."""
    # Load stateful configuration
    config = load_config()
    delay = config.get("initial_delay", 60.0)
    
    conn = sqlite3.connect(DB_PATH)
    logger.info(f"Sentinel started with base delay: {delay:.1f}s. Press Ctrl+C to stop.")
    
    try:
        while True:
            # Re-read config on every loop in case you manually edited the file while it was running!
            config = load_config() 
            
            try:
                # 1. Fetch current listings from the website
                listings = retrieve_listings()
                if not listings:
                    logger.warning("No listings returned – increasing delay.")
                    delay = min(delay * DELAY_SCALE_UP, MAX_DELAY)
                    time.sleep(get_jittered_time(delay))
                    continue

                # 2. Get IDs of all listings already in the DB
                existing_ids = get_existing_ids(conn)

                # 3. Identify new listings
                new_listings = []
                for listing in listings:
                    listing_id = listing.get('listingID')
                    if listing_id and listing_id not in existing_ids:
                        new_listings.append(listing)

                new_count = len(new_listings)

                # 4. Store new listings (if any)
                if new_listings:
                    logger.info(f"Storing {new_count} new listings.")
                    store_listings(new_listings, db_path=DB_PATH)
                else:
                    logger.info("No new listings found.")

                # 5. Adjust delay based on result and update config if needed
                delay = adjust_delay(delay, new_count, config)

                # 6. Wait before next check (with random jitter)
                sleep_time = get_jittered_time(delay)
                logger.debug(f"Sleeping for {sleep_time:.1f}s (Base: {delay:.1f}s)")
                time.sleep(sleep_time)

            except sqlite3.OperationalError as e:
                # Reconnect on DB error
                logger.error(f"Database error: {e} – reconnecting...")
                conn.close()
                conn = sqlite3.connect(DB_PATH)
                delay = min(delay * DELAY_SCALE_UP, MAX_DELAY)
                time.sleep(get_jittered_time(delay))
                
            except Exception as e:
                logger.error(f"Unexpected error in main loop: {e}")
                delay = min(delay * DELAY_SCALE_UP, MAX_DELAY)
                time.sleep(get_jittered_time(delay))

    except KeyboardInterrupt:
        logger.info("Shutting down sentinel (Ctrl+C caught).")
    finally:
        conn.close()
        logger.info("Database connection closed.")

if __name__ == '__main__':
    run_sentinel()