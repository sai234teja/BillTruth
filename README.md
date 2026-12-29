# BillTruth



Understand your electricity bill. Find unusual changes. Know what to verify.\



BillTruth helps consumers extract, review, save and compare electricity bills, understand changes, and track monthly electricity usage and spending.



## Features



- Electricity bill extraction using Sarvam Document AI.

- Review and edit extracted values before saving.

- Customer and service-connection management.

- Compare bills belonging to the same connection.

- AI explanations in Telugu, Hindi and English.

- Saved bill history and revision tracking.

- Monthly consumption and spending insights when valid billing dates are available.



## Technology Stack



- \Frontend:\ React, TypeScript, Vite, Tailwind CSS

- \Backend:\ Python, FastAPI, SQLite, Pydantic

- \AI:\ Sarvam Document AI and Sarvam 105B



## Sarvam AI Integration



Sarvam Document AI:\ Extracts structured electricity bill details, including consumption, payable amount, dates, meter readings and service connection identifiers.



Sarvam 105B:\ Explains verified bill comparison results in Telugu, Hindi and English. It is instructed not to invent tariff rules or change calculated values.



## Application Workflow



1\. Select a customer and electricity connection.

2\. Upload an electricity bill.

3\. Extract bill details using Sarvam Document AI.

4\. Review and correct extracted information.

5\. Save the confirmed bill.

6\. Upload and save a subsequent bill for the same connection.

7\. Compare the saved bills and request an explanation.

8\. Explore available monthly insights and bill history.



## Setup



### Prerequisites



- Python 3.10+

- Node.js and npm

- Sarvam API key



### Backend



Open PowerShell in the project folder:



&#x20;   cd backend

&#x20;   python -m venv .venv

&#x20;   .\\.venv\\Scripts\\Activate.ps1

&#x20;   pip install -r requirements.txt



Create a file named `.env` inside the backend folder:



&#x20;   SARVAM\_API\_KEY=your\_sarvam\_api\_key



Start the backend:



&#x20;   python -m uvicorn main:app --reload



API documentation: http://127.0.0.1:8000/docs



### Frontend



Open another terminal in the project folder:



&#x20;   cd frontend

&#x20;   npm install

&#x20;   npm run dev



Open the local URL displayed by Vite.



## Important Limitations



- Extracted values should be reviewed before saving.

- BillTruth does not certify that a bill is overcharged.

- Tariff and subsidy eligibility must be verified against applicable official sources.

- Missing values are not treated as confirmed zero values.

- Monthly analytics depend on available billing dates.



## Hackathon Track



Save More Money\



Built with React, FastAPI, SQLite and Sarvam AI.
