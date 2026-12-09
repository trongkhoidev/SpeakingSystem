#!/bin/bash

# SpeakingSystem Quick Setup Script

echo "🎓 SpeakingSystem Setup Script"
echo "========================="
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 not found. Please install Python 3.11+"
    exit 1
fi
echo "✅ Python 3 found: $(python3 --version)"

# Check Node
if ! command -v node &> /dev/null; then
    echo "❌ Node.js not found. Please install Node.js 18+"
    exit 1
fi
echo "✅ Node.js found: $(node --version)"

# Setup Backend
echo ""
echo "📦 Setting up Backend..."
cd backend || exit 1
python3 -m venv venv
source venv/bin/activate
# Upgrade pip first
python3 -m pip install --upgrade pip setuptools -q
# Install requirements with flexible versions
python3 -m pip install -q -r requirements.txt
echo "✅ Backend dependencies installed"
if [ -f .env ]; then
    echo "ℹ️  backend/.env already exists; leaving it untouched"
else
    cp .env.example .env
    echo "⚠️  Please edit backend/.env with your API keys"
fi
deactivate

# Setup Frontend
echo ""
echo "📦 Setting up Frontend..."
cd ../frontend || exit 1
npm install --legacy-peer-deps -q
echo "✅ Frontend dependencies installed"

cd ..

# Setup guide
echo ""
echo "🚀 Setup Complete!"
echo ""
echo "Next steps:"
echo "1. Edit backend/.env with your API keys:"
echo "   - JWT_SECRET (required; the app refuses to start without it)"
echo "   - OPENAI_API_KEY (required for speech transcription)"
echo "   - GEMINI_API_KEY (or DEEPSEEK_API_KEY / GROQ_API_KEY, matching LLM_PROVIDER)"
echo "   - GOOGLE_CLIENT_ID (required for Google login)"
echo "   - DB_SERVER, DB_NAME, DB_USER, DB_PASSWORD (Azure SQL)"
echo "   - AZURE_STORAGE_CONNECTION_STRING (audio storage)"
echo ""
echo "2. Initialize the database:"
echo "   cd backend"
echo "   source venv/bin/activate"
echo "   alembic upgrade head   # or python init_db.py"
echo "   python seed_questions.py"
echo ""
echo "3. Run the development environment:"
echo "   ./start.sh"
echo ""
echo "Visit http://localhost:5173 to start!"
