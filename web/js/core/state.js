/* État partagé de l'interface (remplace window.__me et window.__webmail).
   me : réponse de /api/me ; webmail : adresse d'Outlook sur le web, connue après la lecture des mails ;
   mailRetour : pourquoi la dernière connexion Outlook n'a pas abouti, affiché par le formulaire de connexion ;
   notebook : même chose pour Gemini Notebook ({ message, lien }), affiché dans les Réglages et dans Révision ;
   notebookMatiere : la matière dont la fenêtre d'envoi s'ouvre au retour de chez Google. */
export const state = { me: null, webmail: null, mailRetour: "", notebook: null, notebookMatiere: null };
