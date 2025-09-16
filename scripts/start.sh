#!/bin/bash
# start.sh - Startup script for FastAPI Web Scraper

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}FastAPI Web Scraper - Startup Script${NC}"
echo "======================================"

# Check Python version
python_version=$(python3 --version 2>&1 | grep -Po '(?<=Python )\d+\.\d+')
if [[ $(echo "$python_version >= 3.8" | bc -l) -eq 0 ]]; then
    echo -e "${RED}Error: Python 3.8+ required. Found: $python_version${NC}"
    exit 1
fi

echo -e "${GREEN}✓ Python version: $python_version${NC}"

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo -e "${YELLOW}Creating virtual environment...${NC}"
    python3 -m venv venv
fi

# Activate virtual environment
echo -e "${YELLOW}Activating virtual environment...${NC}"
source venv/bin/activate

# Install/upgrade dependencies
echo -e "${YELLOW}Installing dependencies...${NC}"
pip install --upgrade pip
pip install -r requirements.txt

# Create necessary directories
echo -e "${YELLOW}Creating directories...${NC}"
mkdir -p scraped_content
mkdir -p markdown_output  
mkdir -p vector_db
mkdir -p uploads
mkdir -p logs

# Check for Chrome/Chromium
if command -v google-chrome &> /dev/null; then
    echo -e "${GREEN}✓ Chrome found${NC}"
elif command -v chromium-browser &> /dev/null; then
    echo -e "${GREEN}✓ Chromium found${NC}"
else
    echo -e "${YELLOW}⚠ Chrome/Chromium not found. Installing...${NC}"
    
    # Detect OS and install Chrome
    if [[ "$OSTYPE" == "linux-gnu"* ]]; then
        # Linux
        sudo apt-get update
        sudo apt-get install -y chromium-browser chromium-chromedriver
    elif [[ "$OSTYPE" == "darwin"* ]]; then
        # macOS
        if command -v brew &> /dev/null; then
            brew install --cask google-chrome
        else
            echo -e "${RED}Please install Chrome manually from https://www.google.com/chrome/${NC}"
        fi
    else
        echo -e "${RED}Please install Chrome manually from https://www.google.com/chrome/${NC}"
    fi
fi

# Check if main.py exists
if [ ! -f "main.py" ]; then
    echo -e "${RED}Error: main.py not found. Please ensure all files are in the project directory.${NC}"
    exit 1
fi

# Start the server
echo -e "${GREEN}Starting FastAPI server...${NC}"
echo -e "${BLUE}Dashboard: http://localhost:8000${NC}"
echo -e "${BLUE}API Docs: http://localhost:8000/docs${NC}"
echo -e "${YELLOW}Press Ctrl+C to stop${NC}"
echo "======================================"

uvicorn main:app --host 0.0.0.0 --port 8000 --reload