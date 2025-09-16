# install.sh - One-time installation script
#!/bin/bash

echo "FastAPI Web Scraper - Installation Script"
echo "========================================="

# Update system packages (Linux)
if [[ "$OSTYPE" == "linux-gnu"* ]]; then
    echo "Updating system packages..."
    sudo apt-get update
    
    # Install Python and dependencies
    sudo apt-get install -y python3 python3-pip python3-venv
    
    # Install Chrome and ChromeDriver
    sudo apt-get install -y chromium-browser chromium-chromedriver
    
    # Install additional tools
    sudo apt-get install -y curl wget git
    
elif [[ "$OSTYPE" == "darwin"* ]]; then
    echo "macOS detected. Please install:"
    echo "1. Python 3.8+ from https://python.org"
    echo "2. Chrome from https://google.com/chrome"
    echo "3. Optionally: Homebrew from https://brew.sh"
    
else
    echo "Windows/Other OS detected. Please install:"
    echo "1. Python 3.8+ from https://python.org"
    echo "2. Chrome from https://google.com/chrome"
    echo "3. Git from https://git-scm.com"
fi

# Make scripts executable
chmod +x start.sh
chmod +x stop.sh
chmod +x docker-start.sh

echo "Installation complete!"
echo "Run './start.sh' to start the application"