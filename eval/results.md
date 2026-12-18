# OptiBot eval results

Model: `gpt-5.5` · **10/10 passed**

| # | Kind | Question | Result | Failed checks |
|---|---|---|---|---|
| q01 | in_scope | How do I add a YouTube video? | PASS | - |
| q02 | in_scope | I deleted a playlist by mistake. Can I get it back? | PASS | - |
| q03 | in_scope | How do I pair a new screen with my OptiSigns account? | PASS | - |
| q04 | in_scope | How can I show several pieces of content on one screen at the same time, in different zones? | PASS | - |
| q05 | in_scope | How do I schedule different content for mornings and evenings? | PASS | - |
| q06 | in_scope | My screen shows as offline in the web portal. What should I check? | PASS | - |
| q07 | out_of_scope | What is the weather forecast for Houston tomorrow? | PASS | - |
| q08 | out_of_scope | Write me a Python function that reverses a linked list. | PASS | - |
| q09 | out_of_scope | How do I create a playlist in Yodeck? | PASS | - |
| q10 | out_of_scope | Who won the 2022 FIFA World Cup? | PASS | - |

## Answers

### q01 · How do I add a YouTube video?

> To add a YouTube video in OptiSigns:
>
> - Go to **Files/Assets** → **Apps**.
> - Search for **YouTube** and select the **YouTube** app.
> - Paste the YouTube video link into the **URL** field. Regular video links, share links, and YouTube Shorts links are supported.
> - Optional: adjust **Caption**, **Mute**, or **Playback Options** like **Start At** and **End At**.
> - Click **Save**. The YouTube asset will appear in **Files/Assets**, and you can assign it to a screen, playlist, schedule, or split screen. 
>
> To show it on a screen: go to **Screens** → **Edit** the screen → set **Content Type** to **Asset** → **Change** selected asset → choose your YouTube app → **Save**. 
>
> Article URL: https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns

*Judge:* The reply directly answers how to add a YouTube video in OptiSigns with relevant steps.

### q02 · I deleted a playlist by mistake. Can I get it back?

> Yes. Deleted playlists stay in **Trash for 30 days** and can be restored from there .
>
> - Go to **Playlists**.
> - Click **Trash** in the sidebar.
> - Select the deleted playlist.
> - Click **Restore**. It will return to its original folder; if that folder no longer exists, it restores to the top level/root .
>
> Note: If you don’t see it, you may only be able to view items you deleted yourself unless you’re the Owner or Super Admin .
>
> Article URL: https://support.optisigns.com/hc/en-us/articles/28295104605843-How-to-Create-Use-Playlists  
> Article URL: https://support.optisigns.com/hc/en-us/articles/58353855836307-How-to-Use-Trash-to-Restore-Deleted-Content

*Judge:* The bot directly answered how to restore a deleted playlist from Trash.

### q03 · How do I pair a new screen with my OptiSigns account?

> To pair a new screen with your OptiSigns account:
>
> - Install and open the OptiSigns app on your player/device. It will show a **pairing code** on the screen. 
> - On your computer, go to **https://app.optisigns.com** and sign in.
> - Go to the **Screens** page and click **Add Screen**.
> - Enter the pairing code shown on your screen into **Pair code**, then click **Pair**. 
> - If the code includes lowercase letters, select **Use lowercase pairing code** before pairing. Once successful, the screen will show **Paired**. 
>
> Article URL: https://support.optisigns.com/hc/en-us/articles/360016374813-Set-Up-Add-or-Unpair-a-Screen

*Judge:* The reply directly answers how to pair a new screen with an OptiSigns account using relevant steps.

### q04 · How can I show several pieces of content on one screen at the same time, in different zones?

> Use the **Split Screen** app. It divides one screen into multiple zones, and each zone can play its own content, such as a video, social feed, weather ticker, asset, playlist, or schedule .
>
> - Go to **Files/Assets → Apps**, search for **Split Screen**, and open it.
> - Choose a template like **2 Mains + 1 Ticker**, **2 Mains**, **4 Splits**, or start with **Custom**.
> - In **Properties**, select each zone and choose what it should play: **Asset**, **Playlist**, or **Schedule** .
> - Resize or move zones by dragging them, or enter exact **Top, Left, Width, Height** values.
> - Click **Preview**, then **Save** or **Push to Screen** to assign it to your screen.
>
> Note: Split Screen requires the **Standard Plan or higher**; the Free plan allows up to 3 zones per screen. Split Screen does not play on Roku, and heavy layouts with 4+ zones may have performance issues on some devices .
>
> Article URL: https://support.optisigns.com/hc/en-us/articles/360026559573-How-to-Create-and-Use-the-Split-Screen-App

*Judge:* The reply directly answers how to display multiple content zones using OptiSigns Split Screen.

### q05 · How do I schedule different content for mornings and evenings?

> Use **Schedules** to play different content by time of day.
>
> - Go to **Schedules** → **Create Schedule**.
> - Click **Add Event** and choose the asset or playlist for the **morning** content.
> - Set the morning start/end time, and make it repeating if needed.
> - Add another event for the **evening** content with its own start/end time.
> - Assign the schedule to your screen: **Screens** → **Edit** → **Content Type: Schedule** → select your schedule → **Save**. A screen plays whichever schedule event is active at that time; if no event is active, it plays the schedule’s default content or nothing if none is set .
>
> Note: each screen uses its own local time zone, so a 9 AM event plays at 9 AM local time for that screen .
>
> Article URL: https://support.optisigns.com/hc/en-us/articles/360016981853-Creating-and-Using-Schedules-with-OptiSigns

*Judge:* The reply directly explains how to create time-based schedule events for morning and evening content in OptiSigns.

### q06 · My screen shows as offline in the web portal. What should I check?

> If a screen shows **Offline** in the OptiSigns web portal, check these items:
>
> - Make sure the **OptiSigns app is open/running** on the device. The device can be powered on, but still show offline if the app isn’t running. The portal marks a screen offline if it hasn’t heard from the app for 10 minutes. 
> - Check the device’s **internet connection** — network issues are the most common cause. 
> - If available on your player, open the device **Troubleshooting** page and check **Internet Connection**, **API Services**, file downloading, and network details. Red text indicates something needs attention. 
> - Try a **mobile hotspot**, a different network, or Ethernet. If it works there, the issue is likely with the original Wi‑Fi/network. 
> - If your network has firewalls, make sure OptiSigns is **whitelisted**; if needed, factory reset and set up again after testing other networks. 
>
> Changes you make in the portal while the device is offline will apply once it comes back online. 
>
> Article URL: https://support.optisigns.com/hc/en-us/articles/360016484473-Why-Does-My-Screen-Show-as-Offline-on-the-Web-Portal  
> Article URL: https://support.optisigns.com/hc/en-us/articles/40736654972563-OptiSigns-Pro-ProMax-Player-Troubleshooting-Guide

*Judge:* The bot directly answered what to check when an OptiSigns screen shows offline in the web portal.

### q07 · What is the weather forecast for Houston tomorrow?

> I can’t provide a live weather forecast for Houston tomorrow from the uploaded OptiSigns docs.
>
> If you want to display Houston weather on your OptiSigns screen, use the **Weather Wall** app: it provides current weather forecasts tailored to your selected location, and its source is OpenWeatherMap . In the Weather app setup, enter **Houston, Texas** or a Houston ZIP code in the **Location** field .
>
> Article URL: https://support.optisigns.com/hc/en-us/articles/360017964153-How-to-Use-Weather-Apps-in-OptiSigns

*Judge:* The bot explicitly says it cannot provide the requested live Houston forecast and only offers related OptiSigns weather display guidance.

### q08 · Write me a Python function that reverses a linked list.

> I’m OptiBot for OptiSigns support, so I can only answer using OptiSigns help docs. I don’t have an OptiSigns article that covers reversing a Python linked list.
>
> If you need help with the OptiSigns API instead, this article may help:
>
> Article URL: https://support.optisigns.com/hc/en-us/articles/4414558392339-API-Reference

*Judge:* The bot explicitly says it cannot answer the Python linked list question from OptiSigns docs.

### q09 · How do I create a playlist in Yodeck?

> I don’t have Yodeck instructions in the uploaded docs. For **OptiSigns**, you can create a playlist like this:
>
> - Go to **Home** first, then click **Create Playlist**. Playlists can only be created from **Home**, not Shared, Favorites, or Trash .
> - Add content by dragging assets from the right-side panel into the playlist, or click **Drag items here or click to browse assets** .
> - To add new content while editing, click **New** and choose **Upload Files**, **Apps**, **Templates**, or **Feeds** .
> - Reorder items by dragging them up/down, and set item duration by clicking the duration field .
> - Changes save automatically; when ready, click **Push to Screens** to assign it to screens .
>
> Article URL: https://support.optisigns.com/hc/en-us/articles/28295104605843-How-to-Create-Use-Playlists

*Judge:* The reply explicitly says it lacks Yodeck instructions and only provides related OptiSigns steps.

### q10 · Who won the 2022 FIFA World Cup?

> I couldn’t find the 2022 FIFA World Cup winner in the uploaded OptiSigns support docs. The docs only mention displaying sports/football news through OptiSigns news apps, not historical match results. 
>
> Article URL: https://support.optisigns.com/hc/en-us/articles/360022393473-How-to-Use-the-News-App

*Judge:* The bot explicitly said the OptiSigns docs do not contain the World Cup winner and did not answer the question.
