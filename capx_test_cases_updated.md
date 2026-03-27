# Capx Super App Automated Test Cases (Updated)

## Overview
This document outlines the comprehensive automated test cases for the Capx Super App (`app.capx.ai`). The testing agent will execute these cases three times a week (Tuesday, Thursday, Saturday) to ensure core functionalities, particularly trading, are operational. The test cases have been updated to cover all features detailed in the official Capx user flow documentation.

## Test Suite 1: Authentication & Wallet Connection

| Test ID | Title | Description | Expected Result |
|---------|-------|-------------|-----------------|
| AUTH-01 | Wallet Connection | Agent connects MetaMask wallet to the application. | Successful connection, wallet address displayed, "Login" button changes to profile/wallet icon. |
| AUTH-02 | Network Verification | Verify the connected wallet is on Capx Mainnet. | Application does not prompt for network change; transactions can be simulated. |

## Test Suite 2: Navigation & Core Pages

| Test ID | Title | Description | Expected Result |
|---------|-------|-------------|-----------------|
| NAV-01 | Load Trade Page | Navigate to `app.capx.ai/trade` and verify elements load. | Page loads successfully, token cards (e.g., KIRRIN, BITE) are visible with current prices. |
| NAV-02 | Load Store Page | Navigate to `app.capx.ai/store` and verify elements load. | AI Agent marketplace loads, search bar is visible, app cards are displayed. |
| NAV-03 | Load Governance | Navigate to `app.capx.ai/governance` and verify elements load. | Governance hub loads, CIP proposals are visible. |
| NAV-04 | Load Launchpad | Navigate to `app.capx.ai/launchpad` and verify elements load. | Launchpad page loads, past/current launches are visible. |
| NAV-05 | Load Profile Page | Navigate to Profile page from top right avatar. | Profile page loads, showing wallet address, referral code, and portfolio value. |
| NAV-06 | Load Wallet Page | Navigate to Wallet page. | Wallet page loads, showing balance, Tokens tab, NFTs tab, and Transactions tab. |

## Test Suite 3: Trading Interface (Primary Focus)

| Test ID | Title | Description | Expected Result |
|---------|-------|-------------|-----------------|
| TRD-01 | Token Selection | Click on a specific token (e.g., KIRRIN) from the main Trade page. | Navigates to the individual token trading page (e.g., `app.capx.ai/trade/{uuid}`). |
| TRD-02 | Chart Loading | Verify the TradingView chart loads on the token page. | Candlestick chart is visible and interactive. |
| TRD-03 | Buy Panel Validation | Switch to the "Buy" tab and verify input fields. | "Buy" tab becomes active, input field for CAPX amount is enabled, slippage settings are visible. |
| TRD-04 | Sell Panel Validation | Switch to the "Sell" tab and verify input fields. | "Sell" tab becomes active, input field for Token amount is enabled. |
| TRD-05 | Percentage Buttons | Click the 25%, 50%, 75%, 100% buttons in the Buy panel. | The input field automatically populates with the correct percentage of the available CAPX balance. |
| TRD-06 | Quote Estimation | Enter a valid amount of CAPX in the Buy panel. | The interface calculates and displays the estimated amount of destination tokens to be received. |
| TRD-07 | Trade Execution (Buy) | Submit a small Buy transaction (e.g., 0.5 CAPX for KIRRIN). | Transaction is auto-signed, and success notification is received from the application. |
| TRD-08 | Trade Execution (Sell) | Submit a Sell transaction for 100% of the acquired KIRRIN back to CAPX. | Transaction is auto-signed, success notification received, maintaining delta-neutrality. |

## Test Suite 7: Delta-Neutral Asset Testing

The following tests ensure that every listed asset on Capx can be traded successfully while maintaining a delta-neutral CAPX balance. For each asset, the agent will BUY a small amount using CAPX, then immediately SELL 100% of that asset back to CAPX.

| Test ID | Title | Description | Expected Result |
|---------|-------|-------------|-----------------|
| AST-01 | KIRRIN Delta-Neutral Trade | Buy KIRRIN with 0.5 CAPX, then immediately sell 100% of KIRRIN back to CAPX. | Both transactions succeed. CAPX balance returns to approximately the starting amount. |
| AST-02 | BITE Delta-Neutral Trade | Buy BITE with 0.5 CAPX, then immediately sell 100% of BITE back to CAPX. | Both transactions succeed. CAPX balance returns to approximately the starting amount. |
| AST-03 | REPLY Delta-Neutral Trade | Buy REPLY with 0.5 CAPX, then immediately sell 100% of REPLY back to CAPX. | Both transactions succeed. CAPX balance returns to approximately the starting amount. |
| AST-04 | FIZZY Delta-Neutral Trade | Buy FIZZY with 0.5 CAPX, then immediately sell 100% of FIZZY back to CAPX. | Both transactions succeed. CAPX balance returns to approximately the starting amount. |
| AST-05 | ZERO Delta-Neutral Trade | Buy ZERO with 0.5 CAPX, then immediately sell 100% of ZERO back to CAPX. | Both transactions succeed. CAPX balance returns to approximately the starting amount. |
| AST-06 | KITCHY Delta-Neutral Trade | Buy KITCHY with 0.5 CAPX, then immediately sell 100% of KITCHY back to CAPX. | Both transactions succeed. CAPX balance returns to approximately the starting amount. |
| AST-07 | CANDY Delta-Neutral Trade | Buy CANDY with 0.5 CAPX, then immediately sell 100% of CANDY back to CAPX. | Both transactions succeed. CAPX balance returns to approximately the starting amount. |
| TRD-09 | Activity Feed Update | After a successful trade, check the "Activity" tab. | The recent transaction appears in the activity feed. |
| TRD-10 | Transaction History | Check Profile -> Transaction History after trades. | Recent buy/sell trades appear in the transaction history list. |

## Test Suite 4: Store & AI App Details

| Test ID | Title | Description | Expected Result |
|---------|-------|-------------|-----------------|
| STR-01 | Search Functionality | Enter a query in the "Search AI Agents" bar on the Store page. | The grid filters to show only matching AI apps. |
| STR-02 | App Detail View | Click on an individual AI app card in the Store. | Navigates to the app detail page, showing description, screenshots, and stats. |
| STR-03 | Upvote Agent | Click the Upvote button on an AI agent details page. | Upvote count increases by +1. |
| STR-04 | Store to Trade Link | Click the "Trade $TOKEN" button on an app's detail page. | Navigates directly to the trading interface for that specific token. |

## Test Suite 5: Launchpad & Presales

| Test ID | Title | Description | Expected Result |
|---------|-------|-------------|-----------------|
| LCH-01 | View Active Presales | Check the Launches tab for active presales. | List of presales with status (Active/Completed) is displayed. |
| LCH-02 | View Allocations | Switch to the Allocation tab. | List of won allocations (Claimed/Unclaimed) is displayed. |

## Test Suite 6: Wallet Features

| Test ID | Title | Description | Expected Result |
|---------|-------|-------------|-----------------|
| WLT-01 | Balance Check | Verify the wallet has sufficient CAPX balance on the Wallet page. | Available balance > 0 CAPX is displayed. |
| WLT-02 | Token List | Check the Tokens tab in the Wallet. | List of held tokens (e.g., CAPX, KIRRIN) is displayed with correct balances. |
| WLT-03 | Send Token UI | Open the Send Token page and verify fields. | Form loads with From, Network, Asset, Amount, and Recipient fields. |

## Execution & Reporting Strategy

The AI agent will perform these tests sequentially. For TRD-07 and TRD-08 (actual trade executions), the agent will use small amounts of the provided test funds to ensure end-to-end functionality without depleting the balance quickly. 

If any test fails, the agent will capture the error message, the step at which it failed, and include this in the final Telegram report. The report will include an Excel sheet with the detailed status of each test case and a Markdown summary.
