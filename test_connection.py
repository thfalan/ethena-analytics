"""
Quick test script to verify API connection and contract address
"""

import os
from dotenv import load_dotenv
from web3 import Web3

load_dotenv()

ETHERSCAN_API_KEY = os.getenv('ETHERSCAN_API_KEY')
USDe_CONTRACT_ADDRESS = os.getenv('USDe_CONTRACT_ADDRESS')
BERACHAIN_RPC_URL = os.getenv('BERACHAIN_RPC_URL', 'https://rpc.berachain.com')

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

def test_connection():
    print("Testing Berachain Connection...")
    print("="*60)
    
    # Check env vars
    print(f"\n1. Environment Variables:")
    print(f"   USDe_CONTRACT_ADDRESS: {USDe_CONTRACT_ADDRESS or '❌ NOT SET'}")
    print(f"   ETHERSCAN_API_KEY: {'✓ SET' if ETHERSCAN_API_KEY else '⚠ NOT SET (optional)'}")
    print(f"   BERACHAIN_RPC_URL: {BERACHAIN_RPC_URL}")
    
    if not USDe_CONTRACT_ADDRESS:
        print("\n❌ Error: USDe_CONTRACT_ADDRESS is required in .env file")
        return False
    
    # Test RPC connection
    print(f"\n2. Testing RPC Connection:")
    try:
        w3 = Web3(Web3.HTTPProvider(BERACHAIN_RPC_URL))
        if w3.is_connected():
            print(f"   ✓ Connected to {BERACHAIN_RPC_URL}")
            
            # Get latest block
            latest_block = w3.eth.get_block('latest')
            print(f"   ✓ Latest block: {latest_block['number']}")
            print(f"   ✓ Block timestamp: {latest_block['timestamp']}")
        else:
            print(f"   ❌ Could not connect to RPC")
            return False
    except Exception as e:
        print(f"   ❌ Connection error: {e}")
        return False
    
    # Test contract
    print(f"\n3. Testing Contract:")
    try:
        if not Web3.is_address(USDe_CONTRACT_ADDRESS):
            print(f"   ❌ Invalid address format: {USDe_CONTRACT_ADDRESS}")
            return False
        
        contract_address = Web3.to_checksum_address(USDe_CONTRACT_ADDRESS)
        print(f"   ✓ Contract address: {contract_address}")
        
        contract = w3.eth.contract(address=contract_address, abi=ERC20_ABI)
        
        # Get decimals
        decimals = contract.functions.decimals().call()
        print(f"   ✓ Token decimals: {decimals}")
        
        # Test balanceOf with a random address
        test_address = "0x0000000000000000000000000000000000000000"
        balance = contract.functions.balanceOf(test_address).call()
        print(f"   ✓ Contract call successful (test balance: {balance})")
        
        return True
    except Exception as e:
        print(f"   ❌ Contract error: {e}")
        return False

if __name__ == '__main__':
    success = test_connection()
    print("\n" + "="*60)
    if success:
        print("✅ All tests passed! You can run analytics.py")
    else:
        print("❌ Tests failed. Please check your configuration.")
    print("="*60)

