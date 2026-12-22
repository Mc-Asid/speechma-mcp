# Speechma MCP server

Remote MCP server for Speechma TTS, intended for Render free web services.

## Tools
- `speechma_list_voices`: filter voices by language, gender and tier.
- `speechma_check_usage`: check plan and remaining monthly characters.
- `speechma_generate_speech`: generate one MP3 audio result.
- `speechma_generate_batch`: generate up to four MP3 results in one call.

## Deploy to Render
1. Upload these files to a new **private** GitHub repository.
2. In Render, choose **New > Blueprint** and select that repository, or create a Web Service from it.
3. Set Build Command to `pip install -r requirements.txt`.
4. Set Start Command to `python server.py`.
5. Set Health Check Path to `/health`.
6. Add environment variables:
   - `SPEECHMA_API_KEY`: your Speechma API key.
   - `MCP_ACCESS_TOKEN`: create a long random secret (at least 32 characters).
7. Deploy. The MCP endpoint is `https://YOUR-SERVICE.onrender.com/mcp`.
8. Keep both secrets out of GitHub and chat messages.

## Connect from ChatGPT
ChatGPT's current custom MCP connection support depends on the account/workspace plan and is available on Business and Enterprise/Edu on the web. If your account supports custom MCP servers, add a custom MCP server with:
- URL: `https://YOUR-SERVICE.onrender.com/mcp`
- Authentication: Bearer token
- Token: the exact value of `MCP_ACCESS_TOKEN`

The current ChatGPT Free account does not expose custom remote MCP connections. The server can still be tested with an MCP-compatible client or connected later from an eligible ChatGPT workspace.

## Notes
- Speechma's API key is sent only from this server to Speechma.
- Render free services sleep after inactivity and may take about a minute to wake up.
- The API returns MP3 bytes; the MCP server returns them as audio content.
