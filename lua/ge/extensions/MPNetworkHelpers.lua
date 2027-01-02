local M = {}

local stringBuffer = require("string.buffer")
local sendStringBuff = stringBuffer.new()

local ffi = require("ffi")

-- how much unsent data is kept while the launcher is not reading, before new packets are dropped
local maxUnsent = 1024 * 1024

--- State of a socket's receive side, as used by M.receive
M.newReceiveState = function()
	return { state = 'ready', header = "", data = "", missing = 0 }
end

--- Forget anything half received. Needed whenever the socket changes.
M.resetReceive = function(recvState)
	recvState.state, recvState.header, recvState.data, recvState.missing = 'ready', "", "", 0
end

--- State of a socket's send side, as used by M.queuePacket and M.flush
M.newSendState = function()
	return { head = "", queue = {}, size = 0, stalled = false, dropping = false }
end

M.resetSend = function(sendState)
	sendState.head, sendState.queue, sendState.size, sendState.stalled, sendState.dropping = "", {}, 0, false, false
end

--- Queue a whole packet (header included). Packets are only ever dropped whole, so the stream stays aligned.
M.queuePacket = function(sendState, packet)
	if sendState.size >= maxUnsent then
		if not sendState.dropping then
			sendState.dropping = true
			log('E', 'queuePacket', 'The launcher is not reading, dropping packets until it does')
		end
		return false
	end
	table.insert(sendState.queue, packet)
	sendState.size = sendState.size + #packet
	return true
end

--- Send as much queued data as the socket takes right now. Never waits.
-- @return number of bytes sent, and the socket error if not everything went out
M.flush = function(launcherSocket, sendState)
	local total = 0
	while true do
		if sendState.head == "" then
			if #sendState.queue == 0 then
				sendState.stalled, sendState.dropping = false, false
				return total
			end
			sendState.head = table.concat(sendState.queue)
			sendState.queue = {}
		end

		local sent, err, lastSent = launcherSocket:send(sendState.head)
		if not sent then
			lastSent = lastSent or 0
			if lastSent > 0 then
				sendState.head = string.sub(sendState.head, lastSent + 1) -- keep only the rest for later
				sendState.size = sendState.size - lastSent
				total = total + lastSent
			end
			return total, err
		end

		sendState.size = sendState.size - #sendState.head
		total = total + #sendState.head
		sendState.head = ""
	end
end

--- Receives a packet from the launcher, prefixed with a 4-byte binary header. Handles errors and partial receives.
-- Expects `recvState` to be a table of the format:
-- {
--	state = 'ready',
--	data = "",
--	missing = 0,
-- }
-- where state is:
--	'ready': ready to receive a new packet, data is contained within `data` if any
-- 	'partial': `partialData` contains data, we're missing `missing` bytes
-- 	'error': errorneous state
M.receive = function(launcherSocket, recvState)
	if recvState.state == 'ready' then
		local have = recvState.header or "" -- start of a header that arrived split
		local part, headerRecvStatus, partialHeader = launcherSocket:receive(4 - #have)
		local header = have .. (part or partialHeader or "")
		if #header < 4 then
			if headerRecvStatus and headerRecvStatus ~= 'timeout' then
				log('E', 'receive', 'Error: Failed to receive data: '..headerRecvStatus)
				recvState.state = 'error'
				return recvState
			end
			-- nothing or only part of a header yet, carry on next time
			recvState.header = header
			recvState.data = ""
			return recvState
		end
		recvState.header = ""
		--local len = ffi.cast("uint32_t*", ffi.new("char[?]", 4, header))[0]
		local len = ffi.new("uint32_t[1]")
		ffi.copy(len, header, 4)
		len = len[0]
		if not len then
			log('E', 'receive', 'Error: Failed to read header')
			recvState.state = 'error'
			return recvState
		end

		local fullBody, recvStatus, partialBody = launcherSocket:receive(len)
		if not fullBody then
			if recvStatus == 'timeout' then
				-- combine the previously received partial (if any) with this partial
				recvState.data = partialBody
				recvState.state = 'partial'
				recvState.missing = len - #partialBody
				log('W', 'receive', 'Partial receive, missing '..tostring(recvState.missing)..' bytes')
				return recvState
			end

			-- error, either we failed to receive (lost connection), or we received a partial that was too
			-- small to be useful
			log('E', 'receive', 'Error: Failed to receive')
			recvState.state = 'error'
			return recvState
		end
		-- set ready again
		recvState.state = 'ready'
		recvState.data = fullBody
		recvState.missing = 0
	elseif recvState.state == 'partial' then
		-- in case of a partial receive previously, the state holds the previously received data.
		-- it also contains the expected number of bytes to read
		local fullBody, recvStatus, partialBody = launcherSocket:receive(recvState.missing)
		-- AGAIN partial, or just an error
		if not fullBody then
			if recvStatus == 'timeout' then
				-- combine the previously received partial (if any) with this partial
				recvState.data = recvState.data..(partialBody or "")
				recvState.state = 'partial'
				-- subtract what we've received now
				recvState.missing = recvState.missing - #partialBody
				log('W', 'receive', 'Partial receive AGAIN, missing '..tostring(recvState.missing)..' bytes')
				return recvState
			end

			-- error, either we failed to receive (lost connection), or we received a partial that was too
			-- small to be useful
			log('E', 'receive', 'Error: Failed to receive')
			recvState.state = 'error'
			return recvState
		end
		-- finally received everything
		recvState.data = recvState.data..(fullBody or "")
		recvState.missing = 0
		recvState.state = 'ready'
	end
	return recvState
end

local function generatePacketBuffer(packetType,serverVehicleID,data)
	sendStringBuff:reset()
	sendStringBuff:put(packetType)
	if serverVehicleID then
		sendStringBuff:put(":",serverVehicleID)
	end
	if data then
		sendStringBuff:put(":",data) -- delete packets doesn't include data
	end
	return sendStringBuff
end

M.generatePacketBuffer = generatePacketBuffer

return M
