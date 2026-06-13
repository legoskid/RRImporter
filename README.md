# RRExporter
This is vibecoded btw

It downloads your rooms, and misc data (like holotars/samplers) and saves them to a local folder. It also downloads all of your past saves as well.

Get your Authorization token from RecNet first. You can easily do that by opening inspect element on the RecNet website, going to the network tab, and looking for requests like `/account/me`. The Authorization token will be in the headers of that request.

Next, get a JSON array of rooms you want to export. I just downloaded the response of `ownedby/me`(?) with HTTP debugger on rec room.

>[!NOTE]
> It has came to my attention that RR is requiring tokens generated from /connect/token and not RecNet to get the correct JSON responses. Make sure you do that.

An example JSON array with a singular room looks like this. Ctrl+F for CurrentSave and make sure it exists, if it does make sure it's not null! (also accidentally included a json.json sample file):
```json
[{"RoomId":7020851198017167858,"Name":"OGRecCon","Description":"RecCon 2022 OGRecCon","ImageName":"5jvbjlxjrz8dpy8busn71r0eu.jpg","WarningMask":0,"CustomWarning":null,"CreatorAccountId":23467245,"State":0,"Accessibility":1,"PublishState":0,"SupportsLevelVoting":false,"IsRRO":false,"IsRecRoomApproved":false,"ExcludeFromLists":false,"ExcludeFromSearch":false,"SupportsScreens":true,"SupportsWalkVR":true,"SupportsTeleportVR":true,"SupportsVRLow":true,"SupportsQuest2":true,"SupportsMobile":true,"SupportsJuniors":true,"MinLevel":0,"AgeRating":1,"CreatedAt":"2024-10-02T20:12:55.2282659Z","PublishedAt":"2024-10-02T20:30:44.7709951Z","BecameRRStudioRoomAt":null,"Stats":{"CheerCount":54,"FavoriteCount":67,"VisitorCount":1468,"VisitCount":1807},"RankingContext":null,"IsDorm":false,"IsPlacePlay":false,"MaxPlayerCalculationMode":0,"MaxPlayers":40,"CloningAllowed":false,"DisableMicAutoMute":false,"DisableRoomComments":false,"EncryptVoiceChat":false,"ToxmodEnabled":false,"LoadScreenLocked":false,"UgcVersion":1,"PersistenceVersion":256,"UgcSubVersion":256,"MinUgcSubVersion":256,"AutoLocalizeRoom":false,"LocalizationContext":{"TargetLocale":null,"Scope":null,"LocalizedFields":["Description","CustomWarning"]},"IsDeveloperOwned":false,"RankedEntityId":"7020851198017167858","BoostCount":0,"DataBlob":"4cp91wgovhuxujwkq7gg744vd.meta","DataBlobHash":"l3apwe6GPAk8yk9U8viAfnIU82A04lejAVpwAsWZ6r0=","CurrentSnapshotId":"d92cf1da-d06e-40f7-5ccd-08de8fce64c6","SubRooms":[{"SubRoomId":1662542493040349477,"RoomId":7020851198017167858,"CreatorAccountId":23467245,"UnitySceneId":"a75f7547-79eb-47c6-8986-6767abcb4f92","Name":"Pavilion_843755","CurrentSave":{"SubRoomDataSaveId":236215383,"SubRoomId":1662542493040349477,"DataBlob":"3ket7549m62qa8pwnv4guqaud.room","DataBlobHash":"czI1kz/zv3yC1m6EV5Eks4YK04g3Ihr6SR7YBDGMLvw=","ReferencedUnityAssetIds":[],"PersistenceVersion":256,"OMVersion":0,"UgcSubVersion":256,"SavedByAccountId":23467245,"SavedOnPlatform":1,"SavedOnDeviceClass":5,"Description":"","Tags":[],"ModerationState":0,"CreatedAt":"2026-04-01T19:26:28.4963113Z"},"LastModeratedSaveModerationState":0,"IsSandbox":true,"MaxPlayers":40,"Accessibility":1,"ShouldAutoStageSaves":true,"StagedSubRoomDataSaveId":236149201}],"Roles":[{"AccountId":590597234,"Role":10,"LastChangedByAccountId":23467245,"InvitedRole":0},{"AccountId":1441386324,"Role":10,"LastChangedByAccountId":23467245,"InvitedRole":0},{"AccountId":3842479,"Role":10,"LastChangedByAccountId":23467245,"InvitedRole":0},{"AccountId":1724689289,"Role":30,"LastChangedByAccountId":1724689289,"InvitedRole":0},{"AccountId":23467245,"Role":255,"LastChangedByAccountId":null,"InvitedRole":0}],"IsJuniorCreated":false,"Tags":[{"Tag":"beta","Type":1},{"Tag":"reccon","Type":0},{"Tag":"limitsv2","Type":1}],"PromoImages":[],"PromoExternalContent":[],"LoadScreens":[],"RestrictedCircuitsAllowListNames":[]}]
```

Then just run the script with the arguments --token (no bearer) and --json and everything will be downloaded.

**NEW FEATURE!** Now it downloads all room images taken, and saves the profiles of the user who uploaded it and the people tagged in them, and people with permissions in the room

## Downloading other people's rooms
You can also download other people's rooms as long as it looks like the above JSON. Note that if the room is private and you do not have perms to see the save history, it won't get the save history.

>[!WARNING]
> I don't know how to decode the protobuf to get the exact string when downloading misc data, so I just check for .htr, .jpg, .png. So check for errors downloading files in the console!
