"""
USDe Balance Analytics for Berachain
Fetches daily balance history and calculates max balances per address per day
"""

import os
import csv
import time
from datetime import datetime, timedelta
from typing import List, Optional
from decimal import Decimal

from dotenv import load_dotenv
import pandas as pd
from web3 import Web3

# Load environment variables
load_dotenv()

# Configuration
ETHERSCAN_API_KEY = os.getenv('ETHERSCAN_API_KEY')
USDe_CONTRACT_ADDRESS = os.getenv('USDe_CONTRACT_ADDRESS')
BERACHAIN_RPC_URL = os.getenv('BERACHAIN_RPC_URL', 'https://rpc.berachain.com')
CHAIN_ID = 80094
CSV_FILE = 'USDe_tracker.csv'

# ERC20 ABI for balanceOf
ERC20_ABI = [
    {
        "constant": True,
        "inputs": [{"name": "_owner", "type": "address"}],
        "name": "balanceOf",
        "outputs": [{"name": "balance", "type": "uint256"}],
        "type": "function"
    },
    {
        "constant": True,
        "inputs": [],
        "name": "decimals",
        "outputs": [{"name": "", "type": "uint8"}],
        "type": "function"
    }
]


def get_last_wednesday() -> datetime:
    """Get the date of the last Wednesday"""
    today = datetime.now().date()
    days_since_wednesday = (today.weekday() - 2) % 7
    if days_since_wednesday == 0:
        # If today is Wednesday, use last Wednesday (7 days ago)
        days_since_wednesday = 7
    last_wednesday = today - timedelta(days=days_since_wednesday)
    return datetime.combine(last_wednesday, datetime.min.time())


def read_addresses_from_csv(filename: str) -> List[str]:
    """Read addresses from CSV file"""
    addresses = []
    try:
        with open(filename, 'r') as f:
            reader = csv.reader(f)
            for row in reader:
                if row and row[0].strip():
                    addr = row[0].strip()
                    if Web3.is_address(addr):
                        addresses.append(Web3.to_checksum_address(addr))
                    else:
                        print(f"Warning: Invalid address format: {addr}")
        print(f"✓ Loaded {len(addresses)} addresses from {filename}")
        return addresses
    except FileNotFoundError:
        print(f"Error: {filename} not found")
        return []


def verify_api_connection() -> bool:
    """Verify API connection and contract address"""
    print("\n=== Verifying API Connection ===")
    
    if not ETHERSCAN_API_KEY:
        print("⚠ Warning: ETHERSCAN_API_KEY not found in .env")
        print("Will attempt to use RPC only")
    
    if not USDe_CONTRACT_ADDRESS:
        print("❌ Error: USDe_CONTRACT_ADDRESS not found in .env")
        return False
    
    if not Web3.is_address(USDe_CONTRACT_ADDRESS):
        print(f"❌ Error: Invalid contract address: {USDe_CONTRACT_ADDRESS}")
        return False
    
    print(f"✓ Contract address: {USDe_CONTRACT_ADDRESS}")
    
    # Try to connect via RPC
    try:
        w3 = Web3(Web3.HTTPProvider(BERACHAIN_RPC_URL))
        if w3.is_connected():
            print(f"✓ Connected to Berachain RPC: {BERACHAIN_RPC_URL}")
            
            # Try to get contract info
            contract = w3.eth.contract(
                address=Web3.to_checksum_address(USDe_CONTRACT_ADDRESS),
                abi=ERC20_ABI
            )
            
            try:
                decimals = contract.functions.decimals().call()
                print(f"✓ Contract verified - Token decimals: {decimals}")
                return True
            except Exception as e:
                print(f"⚠ Warning: Could not read contract decimals: {e}")
                print("  Continuing anyway...")
                return True
        else:
            print("❌ Error: Could not connect to RPC")
            return False
    except Exception as e:
        print(f"⚠ Warning: RPC connection failed: {e}")
        if ETHERSCAN_API_KEY:
            print("  Will try Etherscan API instead")
            return True
        return False


def get_balance_via_rpc(address: str, block_number: Optional[int] = None) -> Optional[Decimal]:
    """Get USDe balance via RPC"""
    try:
        w3 = Web3(Web3.HTTPProvider(BERACHAIN_RPC_URL))
        if not w3.is_connected():
            return None
        
        contract = w3.eth.contract(
            address=Web3.to_checksum_address(USDe_CONTRACT_ADDRESS),
            abi=ERC20_ABI
        )
        
        # Get decimals
        decimals = contract.functions.decimals().call()
        
        # Get balance
        if block_number:
            balance = contract.functions.balanceOf(
                Web3.to_checksum_address(address)
            ).call(block_identifier=block_number)
        else:
            balance = contract.functions.balanceOf(
                Web3.to_checksum_address(address)
            ).call()
        
        return Decimal(balance) / Decimal(10 ** decimals)
    except Exception as e:
        print(f"  Error getting balance for {address}: {e}")
        return None


def get_block_number_for_date(target_date: datetime, w3: Web3) -> Optional[int]:
    """Get block number closest to a specific date using binary search"""
    try:
        # Get current block
        latest_block = w3.eth.get_block('latest')
        latest_block_number = latest_block['number']
        latest_timestamp = latest_block['timestamp']
        
        # If target is in the future, return latest
        if target_date.timestamp() > latest_timestamp:
            return latest_block_number
        
        # Binary search for the block
        low = 0
        high = latest_block_number
        iterations = 0
        max_iterations = 50  # Prevent infinite loops
        
        while low <= high and iterations < max_iterations:
            iterations += 1
            mid = (low + high) // 2
            block = w3.eth.get_block(mid)
            block_time = datetime.fromtimestamp(block['timestamp'])
            
            if block_time < target_date:
                low = mid + 1
            elif block_time > target_date:
                high = mid - 1
            else:
                return mid
        
        return high if high >= 0 else 0
    except Exception as e:
        print(f"  ⚠ Error finding block for date {target_date}: {e}")
        return None


def fetch_daily_balances(addresses: List[str], start_date: datetime) -> pd.DataFrame:
    """Fetch daily balances for all addresses since start_date"""
    print(f"\n=== Fetching balances since {start_date.strftime('%Y-%m-%d')} ===")
    
    start_time = time.time()
    w3 = Web3(Web3.HTTPProvider(BERACHAIN_RPC_URL))
    if not w3.is_connected():
        print("❌ Error: Cannot connect to RPC")
        return pd.DataFrame()
    
    print("✓ RPC connection established")
    
    # Get contract decimals
    print("📋 Reading contract information...", end=" ", flush=True)
    contract = w3.eth.contract(
        address=Web3.to_checksum_address(USDe_CONTRACT_ADDRESS),
        abi=ERC20_ABI
    )
    decimals = contract.functions.decimals().call()
    print(f"✓ Token decimals: {decimals}")
    
    # Generate list of dates to check
    today = datetime.now().date()
    start = start_date.date()
    dates = []
    current = start
    while current <= today:
        dates.append(current)
        current += timedelta(days=1)
    
    total_queries = len(dates) * len(addresses)
    print(f"\n📊 Total queries to make: {total_queries:,} ({len(dates)} days × {len(addresses)} addresses)")
    print(f"⏱️  Estimated time: ~{total_queries * 0.5 / 60:.1f} minutes (assuming 0.5s per query)\n")
    
    results = []
    queries_completed = 0
    day_start_time = None
    
    for day_idx, date in enumerate(dates, 1):
        date_str = date.strftime('%Y-%m-%d')
        day_start_time = time.time()
        print(f"\n{'='*80}")
        print(f"📅 Day {day_idx}/{len(dates)}: {date_str}")
        print(f"{'='*80}")
        
        # Get block number for end of day (23:59:59)
        print(f"🔍 Finding block number for {date_str}...", end=" ", flush=True)
        end_of_day = datetime.combine(date, datetime.max.time().replace(second=59))
        block_number = get_block_number_for_date(end_of_day, w3)
        
        if block_number is None:
            print(f"⚠ Could not find block for {date_str}")
            continue
        
        print(f"✓ Block #{block_number:,}")
        print(f"📞 Fetching balances for {len(addresses)} addresses...")
        
        day_results = []
        address_start_time = time.time()
        
        for addr_idx, addr in enumerate(addresses, 1):
            try:
                # Show progress every 10 addresses or at start/end
                if addr_idx == 1 or addr_idx % 10 == 0 or addr_idx == len(addresses):
                    elapsed = time.time() - address_start_time
                    rate = addr_idx / elapsed if elapsed > 0 else 0
                    remaining = (len(addresses) - addr_idx) / rate if rate > 0 else 0
                    print(f"  [{addr_idx:3d}/{len(addresses)}] {addr[:20]}... "
                          f"(~{remaining:.0f}s remaining for this day)", end="\r", flush=True)
                
                balance = contract.functions.balanceOf(
                    Web3.to_checksum_address(addr)
                ).call(block_identifier=block_number)
                balance_decimal = Decimal(balance) / Decimal(10 ** decimals)
                day_results.append({
                    'date': date_str,
                    'address': addr,
                    'balance': float(balance_decimal)
                })
                queries_completed += 1
                
            except Exception as e:
                print(f"\n  ⚠ Error for {addr}: {e}")
                day_results.append({
                    'date': date_str,
                    'address': addr,
                    'balance': 0.0
                })
                queries_completed += 1
        
        # Clear the progress line
        print(" " * 100, end="\r", flush=True)
        
        # Calculate stats for the day
        if day_results:
            max_balance = max(r['balance'] for r in day_results)
            min_balance = min(r['balance'] for r in day_results)
            avg_balance = sum(r['balance'] for r in day_results) / len(day_results)
            non_zero_count = sum(1 for r in day_results if r['balance'] > 0)
            max_addr = next(r['address'] for r in day_results if r['balance'] == max_balance)
            
            day_elapsed = time.time() - day_start_time
            total_elapsed = time.time() - start_time
            avg_time_per_query = total_elapsed / queries_completed if queries_completed > 0 else 0
            remaining_queries = total_queries - queries_completed
            estimated_remaining = remaining_queries * avg_time_per_query
            
            print(f"✓ Day {day_idx} complete in {day_elapsed:.1f}s")
            print(f"  📊 Stats: Max={max_balance:,.2f} USDe | Min={min_balance:,.2f} | Avg={avg_balance:,.2f} | Non-zero={non_zero_count}/{len(addresses)}")
            print(f"  🏆 Max holder: {max_addr[:42]}...")
            print(f"  ⏱️  Progress: {queries_completed:,}/{total_queries:,} queries ({queries_completed*100/total_queries:.1f}%)")
            print(f"  ⏳ Estimated time remaining: {estimated_remaining/60:.1f} minutes")
        
        results.extend(day_results)
    
    total_elapsed = time.time() - start_time
    print(f"\n{'='*80}")
    print(f"✅ All balances fetched!")
    print(f"⏱️  Total time: {total_elapsed/60:.2f} minutes ({total_elapsed:.1f} seconds)")
    print(f"📊 Average: {total_elapsed/total_queries:.3f} seconds per query")
    print(f"{'='*80}\n")
    
    df = pd.DataFrame(results)
    return df


def calculate_daily_max(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate max balance per address per day.
    Note: Since we fetch one balance per address per day (end-of-day),
    this ensures we have exactly one row per (date, address) combination.
    The max() is technically redundant but ensures data integrity.
    """
    print("\n=== Calculating Daily Maximums ===")
    
    if df.empty:
        return pd.DataFrame()
    
    # Group by date and address to get one row per address per day
    # This gives us: date | address | balance (max for that day for that address)
    daily_max = df.groupby(['date', 'address'])['balance'].max().reset_index()
    daily_max = daily_max.sort_values(['date', 'balance'], ascending=[True, False])
    
    print(f"✓ Generated {len(daily_max):,} rows ({daily_max['date'].nunique()} days × {daily_max['address'].nunique()} addresses)")
    print(f"  Each row represents one address's balance for one day")
    
    return daily_max


def generate_report(daily_max_df: pd.DataFrame, addresses: List[str]) -> None:
    """Generate and display analytics report"""
    print("\n" + "="*80)
    print("USDe BALANCE ANALYTICS REPORT")
    print("="*80)
    
    if daily_max_df.empty:
        print("No data available")
        return
    
    # Overall statistics
    print(f"\n📊 Overall Statistics:")
    print(f"   Total addresses tracked: {len(addresses)}")
    print(f"   Date range: {daily_max_df['date'].min()} to {daily_max_df['date'].max()}")
    print(f"   Total days: {daily_max_df['date'].nunique()}")
    
    # Per-address summary
    print(f"\n📈 Per-Address Summary (Max Balance Ever):")
    address_summary = daily_max_df.groupby('address')['balance'].max().sort_values(ascending=False)
    for addr, max_bal in address_summary.head(20).items():
        print(f"   {addr[:42]:<42} {max_bal:>15,.2f} USDe")
    
    if len(address_summary) > 20:
        print(f"   ... and {len(address_summary) - 20} more addresses")
    
    # Daily breakdown
    print(f"\n📅 Daily Breakdown (Top 5 addresses per day):")
    for date in sorted(daily_max_df['date'].unique()):
        day_data = daily_max_df[daily_max_df['date'] == date].nlargest(5, 'balance')
        print(f"\n   {date}:")
        for _, row in day_data.iterrows():
            print(f"      {row['address'][:42]:<42} {row['balance']:>15,.2f} USDe")
    
    # Save to Excel
    excel_file = 'usde_analytics.xlsx'
    with pd.ExcelWriter(excel_file, engine='openpyxl') as writer:
        # Daily max balances sheet
        daily_max_df.to_excel(writer, sheet_name='Daily Max Balances', index=False)
        
        # Summary sheet
        summary = daily_max_df.groupby('address').agg({
            'balance': ['max', 'mean', 'min']
        }).round(2)
        summary.columns = ['max_balance', 'avg_balance', 'min_balance']
        summary = summary.sort_values('max_balance', ascending=False)
        summary.to_excel(writer, sheet_name='Summary')
        
        # Daily breakdown sheet (pivot table style)
        daily_pivot = daily_max_df.pivot_table(
            index='address',
            columns='date',
            values='balance',
            aggfunc='max',
            fill_value=0
        )
        daily_pivot.to_excel(writer, sheet_name='Daily Breakdown')
    
    print(f"\n💾 Results saved to: {excel_file}")
    print(f"   - Sheet 1: Daily Max Balances")
    print(f"   - Sheet 2: Summary (max/avg/min per address)")
    print(f"   - Sheet 3: Daily Breakdown (pivot table)")


def main():
    """Main execution function"""
    print("="*80)
    print("USDe Balance Analytics for Berachain")
    print("="*80)
    
    # Verify API connection
    if not verify_api_connection():
        print("\n❌ API verification failed. Please check your .env file.")
        return
    
    # Read addresses
    addresses = read_addresses_from_csv(CSV_FILE)
    if not addresses:
        print("\n❌ No valid addresses found")
        return
    
    # Get start date (last Wednesday or Nov 26, 2025, whichever is earlier)
    last_wednesday = get_last_wednesday()
    nov_26_2025 = datetime(2025, 11, 26)
    start_date = min(last_wednesday, nov_26_2025)
    
    print(f"\n📅 Start date: {start_date.strftime('%Y-%m-%d')} (Last Wednesday or Nov 26, 2025)")
    
    # Fetch balances
    df = fetch_daily_balances(addresses, start_date)
    
    if df.empty:
        print("\n❌ No balance data retrieved")
        return
    
    # Calculate daily max
    daily_max_df = calculate_daily_max(df)
    
    # Generate report
    generate_report(daily_max_df, addresses)
    
    print("\n" + "="*80)
    print("✅ Analytics complete!")
    print("="*80)


if __name__ == '__main__':
    main()

