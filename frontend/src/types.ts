export type Profile = {
  isAdmin?: boolean;
  firebaseUid: string;
  displayName: string;
  email: string;
  photoURL?: string;
  emailVerified: boolean;
};
export type Meeting = {
  meetingId: string;
  meetingCode: string;
  title: string;
  hostUid: string;
  hostName: string;
  createdAt: string;
  startedAt?: string;
  endedAt?: string;
  durationSeconds: number;
  messageCount: number;
  participantCount: number;
  agentUsed: boolean;
  agentState: string;
  status: string;
  names: string[];
};
export type Connection = Meeting & {
  livekitUrl: string;
  livekitToken: string;
  role: string;
};
export type Member = {
  userId: string;
  displayName: string;
  joinedAt: string;
  leftAt?: string;
  role: string;
  photoURL?: string;
};
export type Message = {
  messageId: string;
  senderName: string;
  senderId: string;
  photoURL?: string;
  senderType: string;
  content: string;
  createdAt: string;
  clientId: string;
  sources: { url: string; title: string }[];
};
export type Devices = {
  mic: boolean;
  cam: boolean;
  wake: boolean;
  audioinput: string;
  videoinput: string;
  audiooutput: string;
};
